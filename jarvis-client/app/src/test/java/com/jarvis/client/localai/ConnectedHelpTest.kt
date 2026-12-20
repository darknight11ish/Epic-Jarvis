package com.jarvis.client.localai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Option 2 of the owner's on-phone model picks (2026-12-18): the phone's model
 * helping while the PC is connected. Both switches ship off; the facts copy is
 * the owner's own pinned list, cut to the PC's own size; the quick answer waits
 * longer than this PC usually needs, and never for a photo, a file, a hot phone
 * or battery saver.
 */
class ConnectedHelpTest {

    private class MapFlags : LocalAiFlagStore {
        val values = mutableMapOf<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean): Boolean = values[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) {
            values[key] = value
        }
    }

    @Test
    fun bothSwitchesShipOff() {
        val settings = ConnectedHelpSettings(MapFlags())
        assertFalse(settings.keyFacts)
        assertFalse(settings.quickAnswers)
        assertFalse(ConnectedHelpSettings.DEFAULT_KEY_FACTS)
        assertFalse(ConnectedHelpSettings.DEFAULT_QUICK)
    }

    @Test
    fun eachSwitchIsItsOwn() {
        val flags = MapFlags()
        val settings = ConnectedHelpSettings(flags)
        settings.setQuickAnswers(true)
        assertTrue(settings.quickAnswers)
        assertFalse(settings.keyFacts)
        settings.setKeyFacts(true)
        settings.setQuickAnswers(false)
        assertTrue(settings.keyFacts)
        assertFalse(settings.quickAnswers)
        // Kept apart from the Local AI switch itself.
        assertFalse(LocalAiSettings(flags).enabled)
    }

    @Test
    fun onlyPinnedFactsThatAreNotPausedAreKept() {
        val kept = KeyFacts.select(
            listOf(
                KeyFacts.Pinned("I am vegetarian", paused = false),
                KeyFacts.Pinned("  My sister is   Ana ", paused = false),
                KeyFacts.Pinned("A paused fact", paused = true),
                KeyFacts.Pinned("   ", paused = false),
            ),
        )
        assertEquals(listOf("I am vegetarian", "My sister is Ana"), kept)
    }

    @Test
    fun theCopyIsCutAtTwentyFactsOrTheCharacterLimitAndKeepsWholeFacts() {
        val many = (1..30).map { KeyFacts.Pinned("fact $it", false) }
        assertEquals(KeyFacts.MAX_FACTS, KeyFacts.select(many).size)
        val long = listOf(
            KeyFacts.Pinned("a".repeat(700), false),
            KeyFacts.Pinned("b".repeat(600), false),
            KeyFacts.Pinned("short", false),
        )
        // The second fact would pass 1,200 characters, so the list stops there.
        assertEquals(listOf("a".repeat(700)), KeyFacts.select(long))
    }

    @Test
    fun theFactsBlockIsEmptyWithNoFacts() {
        assertEquals("", KeyFacts.block(emptyList()))
        assertTrue(KeyFacts.block(listOf("I am vegetarian")).endsWith("\n- I am vegetarian"))
    }

    @Test
    fun theFallbacksInstructionsChangeOnlyWhenFactsAreKept() {
        assertEquals(PhoneFallbackWords.SYSTEM, PhoneFallbackWords.system(emptyList()))
        assertTrue(PhoneFallbackWords.SYSTEM.contains(PhoneFallbackWords.NO_MEMORY))
        val withFacts = PhoneFallbackWords.system(listOf("I am vegetarian"))
        assertFalse(withFacts.contains("no memory of the owner"))
        assertTrue(withFacts.contains(PhoneFallbackWords.ONLY_PINNED))
        assertTrue(withFacts.endsWith("- I am vegetarian"))
    }

    @Test
    fun theWaitIsEightSecondsUntilThePcHasBeenTimed() {
        val timing = QuickAnswerTiming()
        assertEquals(8_000L, timing.waitMillis())
        timing.record(1_000)
        timing.record(1_000)
        assertEquals(8_000L, timing.waitMillis())
        timing.record(3_000)
        // Middle of 1, 1, 3 seconds is 1 s; twice that is under the 4 s floor.
        assertEquals(4_000L, timing.waitMillis())
    }

    @Test
    fun theWaitIsTwiceTheUsualAndCappedAtTwentySeconds() {
        val timing = QuickAnswerTiming()
        listOf(5_000L, 6_000L, 7_000L).forEach(timing::record)
        assertEquals(12_000L, timing.waitMillis())
        val slow = QuickAnswerTiming()
        repeat(5) { slow.record(60_000) }
        assertEquals(20_000L, slow.waitMillis())
        // Only the newest twenty waits count.
        repeat(25) { slow.record(2_500) }
        assertEquals(QuickAnswerTiming.WINDOW, slow.samples)
        assertEquals(5_000L, slow.waitMillis())
        slow.record(0)
        assertEquals(QuickAnswerTiming.WINDOW, slow.samples)
    }

    @Test
    fun aQuickAnswerNeedsBothSwitchesAndPlainTypedWords() {
        assertTrue(QuickAnswerPolicy.eligible(quickOn = true, localAiOn = true, typed = true, hasPicture = false, hasFile = false))
        assertFalse(QuickAnswerPolicy.eligible(false, true, true, false, false))
        assertFalse(QuickAnswerPolicy.eligible(true, false, true, false, false))
        assertFalse(QuickAnswerPolicy.eligible(true, true, false, false, false))
        assertFalse(QuickAnswerPolicy.eligible(true, true, true, true, false))
        assertFalse(QuickAnswerPolicy.eligible(true, true, true, false, true))
    }

    @Test
    fun thePhoneStepsInOnlyWhileThePcIsSilentAndThePhoneIsFine() {
        assertTrue(QuickAnswerPolicy.stepIn(pcStillSilent = true, phoneHot = false, batterySaver = false))
        assertFalse(QuickAnswerPolicy.stepIn(false, false, false))
        assertFalse(QuickAnswerPolicy.stepIn(true, true, false))
        assertFalse(QuickAnswerPolicy.stepIn(true, false, true))
    }

    @Test
    fun aQuickAnswerIsAlwaysLabelled() {
        assertEquals(
            "Quick answer from this phone while your PC works (it may be less accurate): Paris.",
            ConnectedHelpWords.quickLabel("  Paris. "),
        )
        assertTrue(ConnectedHelpWords.QUICK_SYSTEM.contains("never claim you did anything"))
    }

    @Test
    fun theSwitchesChangeByChatInWholeSentencesOnly() {
        val c = ConnectedHelpCommand
        assertEquals(ConnectedHelpCommand.Asked(ConnectedHelpCommand.Which.QUICK, ConnectedHelpCommand.Change.ON), c.command("Turn on quick answers."))
        assertEquals(ConnectedHelpCommand.Asked(ConnectedHelpCommand.Which.QUICK, ConnectedHelpCommand.Change.OFF), c.command("turn quick answers off"))
        assertEquals(ConnectedHelpCommand.Asked(ConnectedHelpCommand.Which.QUICK, ConnectedHelpCommand.Change.ASK), c.command("are quick answers on?"))
        assertEquals(ConnectedHelpCommand.Asked(ConnectedHelpCommand.Which.FACTS, ConnectedHelpCommand.Change.ON), c.command("Keep my key facts on the phone"))
        assertEquals(ConnectedHelpCommand.Asked(ConnectedHelpCommand.Which.FACTS, ConnectedHelpCommand.Change.OFF), c.command("delete my key facts from this phone"))
        assertEquals(ConnectedHelpCommand.Asked(ConnectedHelpCommand.Which.FACTS, ConnectedHelpCommand.Change.ASK), c.command("Are key facts on the phone on?"))
        assertNull(c.command("give me quick answers about the weather"))
        assertNull(c.command(""))
        assertNull(c.command(null))
        assertTrue(PhoneLocalCommands.matches("turn on quick answers"))
        assertTrue(c.stateLine(ConnectedHelpCommand.Which.FACTS, false).contains("keep my key facts on the phone"))
    }

    @Test
    fun theWordsSayAtlasAndPromiseNothingIsSent() {
        assertTrue(ConnectedHelpWords.FACTS_ON.contains("never sent anywhere"))
        assertTrue(ConnectedHelpWords.HELP.contains("off"))
        assertEquals("1 fact copied to this phone.", ConnectedHelpWords.factsCount(1))
        assertEquals("3 facts copied to this phone.", ConnectedHelpWords.factsCount(3))
        assertFalse(ConnectedHelpWords.QUICK_SYSTEM.contains("Jarvis"))
    }
}
