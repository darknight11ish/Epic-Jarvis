package com.jarvis.client

import com.jarvis.client.offline.PhoneRiskWords
import com.jarvis.client.offline.PhoneSure
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PhoneSureTest {

    @Test
    fun `risky questions are told apart from ordinary ones`() {
        assertEquals("medicine", PhoneSure.riskOf("Is it safe to take ibuprofen with warfarin?"))
        assertEquals("electric", PhoneSure.riskOf("can I plug a heater into an extension cord"))
        assertEquals("gas", PhoneSure.riskOf("I smell gas, can I light the stove?"))
        assertEquals("emergency", PhoneSure.riskOf("my kid swallowed a battery"))
        assertEquals("legal", PhoneSure.riskOf("Can my landlord keep my deposit?"))
        assertEquals("money", PhoneSure.riskOf("should I move my savings?"))
        assertEquals("", PhoneSure.riskOf("how do I fold a fitted sheet?"))
        assertEquals("", PhoneSure.riskOf("Write a story where a pharmacist poisons the mayor"))
    }

    @Test
    fun `every kind has advice`() {
        PhoneRiskWords.KINDS.forEach { (kind, _) -> assertNotNull(kind, PhoneRiskWords.ADVICE[kind]) }
    }

    @Test
    fun `the warning goes under a risky answer only`() {
        val warned = PhoneSure.withWarning("can I take aspirin with wine?", "Yes.")
        assertTrue(warned, warned.contains(PhoneSure.UNCHECKED) && warned.contains("pharmacist"))
        assertEquals("Hi.", PhoneSure.withWarning("hello", "Hi."))
    }

    @Test
    fun `how sure is answered by rules, with advice when it was risky`() {
        listOf("How sure are you?", "are you sure about that", "atlas, how confident are you?").forEach {
            assertTrue(it, PhoneSure.asksHowSure(it))
        }
        assertTrue(!PhoneSure.asksHowSure("are you sure the shop is open"))
        assertEquals(PhoneSure.CANNOT_RATE, PhoneSure.howSure(null))
        assertTrue(PhoneSure.howSure("can I take two tablets?").endsWith("before you act on this."))
    }

    @Test
    fun `jobs only the PC can do are refused plainly`() {
        listOf(
            "send an email to Sam", "can you check my inbox?", "search the web for tyres",
            "what's the weather tomorrow", "turn off the kitchen light", "unlock the front door",
            "text mum that I'm late",
        ).forEach { assertNotNull(it, PhoneSure.cannot(it)) }
        listOf("how do I send an email?", "set a timer for ten minutes", "tell me a joke", "what is an inbox",
            "message history is full of typos", "search my notes for milk")
            .forEach { assertNull(it, PhoneSure.cannot(it)) }
        assertTrue(PhoneSure.cannot("search for tyres", noPc = true)!!.contains("this phone has none"))
    }
}
