package com.jarvis.client.offline

import com.jarvis.client.localai.PhoneFallbackWords
import com.jarvis.client.net.Provenance
import java.time.LocalTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone model's tool list: it only names a tool, and the details are the owner's own. */
class PhoneSuggestTest {

    private val noon = LocalTime.of(12, 0)

    private fun offer(
        tool: PhoneSuggest.Tool,
        said: String,
        incognito: Boolean = false,
        toolsOn: Boolean = true,
        mayKeep: Boolean = false,
    ) = PhoneSuggest.offer(tool, said, Provenance.TYPED, noon, incognito, toolsOn, mayKeep)

    @Test fun the_tool_line_is_taken_off_the_answer() {
        assertEquals("Sure." to PhoneSuggest.Tool.TIMER, PhoneSuggest.split("Sure.\nTOOL: timer"))
        assertEquals(PhoneSuggest.TOOL_ONLY to PhoneSuggest.Tool.PC, PhoneSuggest.split("tool: PC."))
        assertEquals("Hello." to null, PhoneSuggest.split("Hello."))
        assertEquals("Sent." to null, PhoneSuggest.split("Sent."))
    }

    @Test fun a_timer_length_comes_from_the_owners_words() {
        val o = offer(PhoneSuggest.Tool.TIMER, "the eggs need 6 minutes, tell me when")!!
        assertEquals("Set a timer for 6 minutes", o.button)
        assertEquals(360, (o.action as PhoneTools.Action.Timer).seconds)
        assertEquals(
            5400,
            (offer(PhoneSuggest.Tool.TIMER, "I need 1 hour 30 minutes on this")!!.action as PhoneTools.Action.Timer).seconds,
        )
    }

    @Test fun no_length_or_two_lengths_offers_nothing() {
        assertNull(offer(PhoneSuggest.Tool.TIMER, "tell me when the eggs are done"))
        assertNull(offer(PhoneSuggest.Tool.TIMER, "eggs take 6 minutes and toast 2 minutes"))
    }

    @Test fun an_alarm_time_comes_from_the_owners_words() {
        val o = offer(PhoneSuggest.Tool.ALARM, "I have to be up at 6:30 am tomorrow")!!
        assertEquals("Set an alarm for 6:30 AM tomorrow", o.button)
        assertNull(offer(PhoneSuggest.Tool.ALARM, "wake me early"))
        assertNull(offer(PhoneSuggest.Tool.ALARM, "I left at 9 am today"))
    }

    @Test fun incognito_stores_nothing_for_later() {
        assertNull(offer(PhoneSuggest.Tool.NOTE, "milk is low", incognito = true))
        assertNull(offer(PhoneSuggest.Tool.PC, "check the garage", incognito = true, mayKeep = true))
        val timer = offer(PhoneSuggest.Tool.TIMER, "eggs need 6 minutes", incognito = true)!!
        assertNull((timer.action as PhoneTools.Action.Timer).label)
    }

    @Test fun switches_are_honoured() {
        assertNull(offer(PhoneSuggest.Tool.NOTE, "milk is low", toolsOn = false))
        assertNull(offer(PhoneSuggest.Tool.PC, "check the garage", mayKeep = false))
        assertEquals(PhoneSuggest.PC_BUTTON, offer(PhoneSuggest.Tool.PC, "check the garage", mayKeep = true)!!.button)
    }

    @Test fun the_model_is_told_its_job_and_its_tools() {
        for (line in listOf("TOOL: timer", "TOOL: alarm", "TOOL: note", "TOOL: pc", "Your job")) {
            assertTrue(line, PhoneFallbackWords.SYSTEM.contains(line))
        }
    }

    @Test fun a_kept_message_carries_the_phone_answer() {
        var file: String? = null
        val store = object : PcWaitStore {
            override fun read() = file
            override fun write(text: String) { file = text }
        }
        val list = PcWaitList(store) { 0L }
        list.add("how tall is it", Provenance.TYPED)
        list.noteAnswer(" how tall is it ", "About 3 m.")
        assertEquals("About 3 m.", PcWaitList(store) { 0L }.state.value.items.single().phoneAnswer)
    }
}
