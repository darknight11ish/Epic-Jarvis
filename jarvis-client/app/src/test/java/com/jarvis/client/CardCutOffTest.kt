package com.jarvis.client

import com.jarvis.client.net.CardDetail
import com.jarvis.client.net.SignedApproval
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** A card cut at the gate's 4000 characters cannot be approved from the phone. */
class CardCutOffTest {
    @Test
    fun aTruncatedDetailIsCutOffAndAWholeOneIsNot() {
        assertTrue(CardDetail.cutOff(("{\"text\": \"" + "x".repeat(5000)).take(4000)))
        assertFalse(CardDetail.cutOff("{\"text\": \"" + "x".repeat(5000) + "\"}"))
        assertFalse(CardDetail.cutOff("{\"text\": \"short"))
        assertFalse(CardDetail.cutOff(null))
    }

    @Test
    fun thePcsRefusalIsSaidInItsOwnWords() {
        val word = SignedApproval.refusalIn("{\"owner_check\": \"too_long\"}")
        assertEquals(CardDetail.CUT_OFF_LINE, SignedApproval.refusalWords(word))
    }
}
