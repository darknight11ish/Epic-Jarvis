package com.jarvis.client

import com.jarvis.client.net.CardRisk
import com.jarvis.client.net.CardSummary
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.PendingItem
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The risk rating on the phone (net/CardRisk.kt; backend jarvis_card_risk.py). */
class CardRiskTest {
    private fun obj(text: String): JsonObject = JarvisJson.parseToJsonElement(text).jsonObject

    private val raw = """
        {"level":"high","label":"High risk","reasons":[
          {"code":"new","words":"New address for Atlas","more":"m","level":"high","keep":true},
          {"code":"undo","words":"Can't be unsent","more":"m","level":"medium","keep":true},
          {"code":"reach","words":"Leaves this PC","more":"m","level":"medium","keep":false}],
         "note":{"state":"done","found":[
          {"code":"ai_asks_money","words":"Asks for money","more":"m","level":"high","keep":true}]}}
    """

    @Test
    fun an_older_pc_sends_no_rating() {
        val item = JarvisJson.decodeFromString(PendingItem.serializer(), """{"id":"1"}""")
        assertNull(CardRisk.read(item.rating))
    }

    @Test
    fun a_row_rating_is_read() {
        val item = JarvisJson.decodeFromString(PendingItem.serializer(), """{"id":"1","rating":$raw}""")
        val rating = CardRisk.read(item.rating)
        assertNotNull(rating)
        assertEquals("High risk", rating!!.label)
        assertEquals("AI note: asks for money", CardRisk.noteLine(rating))
    }

    @Test
    fun an_unknown_level_is_high() {
        assertEquals("high", CardRisk.read(obj("""{"level":"harmless"}"""))!!.level)
    }

    @Test
    fun kept_reasons_are_never_folded_away() {
        val rating = CardRisk.read(obj(raw))!!
        for (onCard in listOf(true, false)) {
            val short = CardRisk.shortReasons(rating, onCard)
            assertTrue("New address for Atlas" in short && "Can't be unsent" in short)
        }
        assertEquals(2, CardRisk.shortReasons(rating, false).size)
        assertEquals(3, CardRisk.shortReasons(rating, true).size)
    }

    @Test
    fun the_card_settings_are_read_and_only_offered_values_are_sent() {
        val view = CardSummary.parse(
            obj(
                """{"mode":"start_short","options":[
                  {"id":"text_size","title":"Card text","value":"large",
                   "choices":[{"id":"normal","label":"Normal"},{"id":"large","label":"Larger"}]}]}""",
            ),
        )!!
        assertTrue(CardSummary.look(view).largeText)
        assertTrue(CardSummary.look(view).reasonsOnCard)
        assertNotNull(CardSummary.optionBody(view, "text_size", "normal"))
        assertNull(CardSummary.optionBody(view, "text_size", "tiny"))
        assertNull(CardSummary.optionBody(view, "risk_rating", "off"))
        assertEquals("""{"reset":true}""", CardSummary.resetBody())
    }
}
