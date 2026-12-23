package com.jarvis.client

import com.jarvis.client.net.ChatHistory
import com.jarvis.client.net.ChatLog
import com.jarvis.client.net.JarvisApi
import com.jarvis.client.net.PromptCoach
import com.jarvis.client.net.Provenance
import com.jarvis.client.offline.PcWaitRules
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The prompt coach review of 2026-12-23: the phone waits as long as the PC,
 * words the coach wrote are never tagged "typed", and the PC can tell the phone
 * asked.
 */
class PromptCoachReviewTest {

    @Test
    fun thePhoneWaitsLongerThanThePcDoes() {
        // jarvis_prompt_coach.TIMEOUT_SECONDS is 120.
        val api = JarvisApi(FakeHost(), FakeTokens())
        assertTrue(api.coachCall.callTimeoutMillis > 120_000)
        assertTrue(api.coachCall.readTimeoutMillis > 120_000)
    }

    @Test
    fun theRequestSaysItIsThePhone() {
        val body = Json.parseToJsonElement(PromptCoach.coachBody("a b c", emptyList())) as JsonObject
        assertEquals(JsonPrimitive("phone"), body["platform"])
    }

    @Test
    fun wordsTheCoachWroteAreNeverTyped() {
        val own = listOf(Provenance.TYPED, Provenance.VOICE, Provenance.SUGGESTION)
        assertEquals(Provenance.SUGGESTION, Provenance.coachedTag(Provenance.TYPED, own))
        assertEquals(Provenance.PASTED, Provenance.coachedTag(Provenance.PASTED, own))
        assertEquals(Provenance.PASTED, Provenance.coachedTag(Provenance.TYPED, listOf(Provenance.SHARED)))
        assertEquals(Provenance.PASTED, Provenance.coachedTag(Provenance.TYPED, listOf("unknown")))
        assertEquals(Provenance.SUGGESTION, Provenance.forComposer(pasted = false, coached = true))
        assertEquals(Provenance.PASTED, Provenance.forComposer(pasted = true, coached = true))
    }

    @Test
    fun theTagStaysUntilTheBoxIsEmptied() {
        assertTrue(Provenance.coachedAfter(true, "a rewrite", "a rewrite, edited"))
        assertFalse(Provenance.coachedAfter(true, "a rewrite", ""))
        assertFalse(Provenance.coachedAfter(true, "", "new words"))
    }

    @Test
    fun theTagIsKeptAndShownAndAKeptMessageIsNotLost() {
        val turns = ChatHistory.asking("q", Provenance.SUGGESTION, picture = true)
        assertEquals(Provenance.PICTURE_CAPTION, turns.last().provenance)
        assertEquals("written by the prompt coach", ChatLog.provenanceMark(Provenance.SUGGESTION))
        assertTrue(PcWaitRules.keeps(Provenance.SUGGESTION, false, false, false))
    }

    @Test
    fun theReasonForNoRewriteIsRead() {
        val critique = PromptCoach.parseCritique(
            Json.parseToJsonElement(
                """{"coach": {"score": 4, "clear": false, "issues": [], "suggestion": "",
                    "suggestion_note": "Strayed."}}""",
            ) as JsonObject,
        )!!
        assertEquals("Strayed.", critique.suggestionNote)
    }
}
