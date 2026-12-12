package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.Approvals
import com.jarvis.client.net.CheckinList
import com.jarvis.client.net.DesktopWrite
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Check-ins you write yourself, the phone's half (2026-12-12): it reads the PC's
 * list and asks for ONE change at a time. Turning it on only asks; nothing here
 * says "on" because of a tap.
 */
class CheckinListTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    private fun answer(enabled: Boolean = false, waiting: Boolean = false) = """{"ok": true, "checkin_list": {
        "enabled": $enabled, "waiting": $waiting, "every_hours": 6, "every_choices": [1, 2, 3, 4, 6, 8, 12, 24],
        "max_items": 12, "items": [
          {"id": "a1", "text": "email from Sam", "kind": "mail_from", "can_check": true,
           "what": "Atlas looks for new email from this sender."},
          {"id": "b2", "text": "the weather", "kind": "unknown", "can_check": false,
           "what": "Atlas can't check this yet."}]}}"""

    @Test
    fun theListIsReadWithThePcsOwnWords() {
        val v = CheckinList.read(obj(answer()))!!
        assertFalse(v.enabled)
        assertEquals(6, v.everyHours)
        assertEquals(listOf(1, 2, 3, 4, 6, 8, 12, 24), v.everyChoices)
        assertEquals(listOf("a1", "b2"), v.items.map { it.id })
        assertTrue(v.items[0].canCheck)
        assertFalse(v.items[1].canCheck)
        assertEquals("Atlas can't check this yet.", v.items[1].what)
    }

    @Test
    fun itStartsOffAndTurningOnOnlyAsks() {
        val off = CheckinList.read(obj(answer()))!!
        assertEquals("Turn on…", off.buttonLabel)
        assertTrue(off.canToggle)
        assertTrue(off.stateLabel.startsWith("Off."))
        val asking = CheckinList.read(obj(answer(waiting = true)))!!
        assertFalse("never shown on while a card waits", asking.enabled)
        assertEquals("Waiting for your yes…", asking.buttonLabel)
        assertFalse("a second ask while one card waits would raise a second card", asking.canToggle)
        val on = CheckinList.read(obj(answer(enabled = true)))!!
        assertEquals("Turn off", on.buttonLabel)
        assertTrue("the off switch is always easy", on.canToggle)
        assertTrue(on.stateLabel.contains("every 6 hours"))
        assertTrue(on.stateLabel.contains("quiet hours"))
    }

    @Test
    fun anAnswerWithNoListIsNeverDrawnAsEmptyAndOff() {
        assertNull(CheckinList.read(obj("""{"ok": true}""")))
        assertNull(CheckinList.read(null))
    }

    @Test
    fun eachRequestSendsExactlyOneKnownKey() {
        assertEquals(setOf("enabled"), obj(CheckinList.enabledBody(true)).keys)
        assertEquals(setOf("every_hours"), obj(CheckinList.everyBody(2)).keys)
        assertEquals(setOf("add"), obj(CheckinList.addBody("  my habits ")).keys)
        assertEquals("my habits", obj(CheckinList.addBody("  my habits ")).getValue("add").toString().trim('"'))
        assertEquals(setOf("remove"), obj(CheckinList.removeBody("a1")).keys)
        assertEquals(setOf("run"), obj(CheckinList.runBody()).keys)
    }

    @Test
    fun theWordsAfterAChangeAreThePcsOrSayACardWaits() {
        assertEquals("Check-ins are off.", CheckinList.said(DesktopWrite.Outcome.Done("Check-ins are off.")))
        val waiting = CheckinList.said(DesktopWrite.Outcome.Waiting(null))
        assertTrue(waiting.contains(Approvals.WHERE))
        assertTrue(CheckinList.said(DesktopWrite.Outcome.Refused("The list is full.")).startsWith("Nothing changed."))
        assertNotNull(CheckinList.failure(ApiError.NotFound))
        assertNull(CheckinList.failure(ApiError.BadToken))
    }

    @Test
    fun everyWordsMatchTheDesktopsSelect() {
        assertEquals("hour", CheckinList.everyWords(1))
        assertEquals("6 hours", CheckinList.everyWords(6))
        assertEquals("day", CheckinList.everyWords(24))
    }

    @Test
    fun thePlateIsOnBrainAndListedInItsSection() {
        val root = generateSequence(File("").absoluteFile) { it.parentFile }
            .first { File(it, "src/main/java/com/jarvis/client").isDirectory }
        val screens = File(root, "src/main/java/com/jarvis/client/ui/screens")
        assertTrue(File(screens, "BrainScreen.kt").readText().contains("plate(\"checkin-list\""))
        assertTrue(File(screens, "BrainSections.kt").readText().contains("Plate(\"checkin-list\""))
    }
}
