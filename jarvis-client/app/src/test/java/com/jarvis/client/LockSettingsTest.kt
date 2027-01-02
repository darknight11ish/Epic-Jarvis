package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.Approvals
import com.jarvis.client.net.DesktopWrite
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.LockSettings
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Lock private files, the phone's half (2026-12-11): it reads the PC's list and
 * ASKS for one change. A tap raises ONE card on the PC; nothing is locked by the
 * phone, and nothing says "locked" because of a tap.
 */
class LockSettingsTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    private val answer = """{"ok": true, "library": true, "files": [
        {"id": "memory", "title": "Memory", "state": "plain", "locked": false,
         "said": "Not locked.", "can_lock": true, "can_unlock": false},
        {"id": "mood", "title": "Mood log", "state": "locked", "locked": true,
         "said": "Will be unlocked when Atlas next starts.", "can_lock": false, "can_unlock": false},
        {"id": "receipts", "title": "Receipts", "state": "missing", "locked": false,
         "said": "", "can_lock": false, "can_unlock": false}]}"""

    @Test
    fun theFilesAreReadWithThePcsOwnWords() {
        val v = LockSettings.read(obj(answer))!!
        assertEquals(listOf("memory", "mood", "receipts"), v.files.map { it.id })
        assertFalse(v.libraryMissing)
        val memory = v.files[0]
        assertEquals("Lock…", memory.buttonLabel)
        assertEquals("lock", memory.change)
        assertTrue(memory.canAct)
        assertEquals("Not locked", memory.stateLabel)
        val mood = v.files[1]
        assertEquals("Unlock…", mood.buttonLabel)
        assertEquals("unlock", mood.change)
        assertFalse("a change already waiting for the restart cannot be asked twice", mood.canAct)
        assertEquals("Will be unlocked when Atlas next starts.", mood.said)
        assertEquals("Not created yet", v.files[2].stateLabel)
        assertFalse(v.files[2].canAct)
    }

    @Test
    fun anAnswerWithNoListIsNeverDrawnAsNothingLocked() {
        assertNull(LockSettings.read(obj("""{"title": "x"}""")))
        assertNull(LockSettings.read(null))
        assertTrue(LockSettings.read(obj("""{"files": []}"""))!!.files.isEmpty())
    }

    @Test
    fun aMissingLibraryIsSaid() {
        assertTrue(LockSettings.read(obj("""{"library": false, "files": []}"""))!!.libraryMissing)
    }

    @Test
    fun thePcsNotesAreReadAndAnOlderPcHasNone() {
        val v = LockSettings.read(obj("""{"files": [], "notes": ["Make a backup first.", "", 7]}"""))!!
        assertEquals(listOf("Make a backup first."), v.notes)
        assertTrue(LockSettings.read(obj(answer))!!.notes.isEmpty())
    }

    @Test
    fun aRequestSendsOnlyTheFileAndTheChange() {
        val sent = obj(LockSettings.body("memory", "lock"))
        assertEquals(setOf("file", "change"), sent.keys)
        assertEquals("memory", sent["file"].toString().trim('"'))
        assertEquals("lock", sent["change"].toString().trim('"'))
        assertEquals("/api/lock", LockSettings.PATH)
    }

    @Test
    fun whatIsSaidAfterAskingFollowsTheAnswer() {
        val waiting = LockSettings.said("Memory", DesktopWrite.Outcome.Waiting(null))
        assertTrue(waiting.contains(Approvals.WHERE))
        assertTrue(waiting.contains("Nothing changes unless you say yes"))
        assertFalse(waiting.contains("Locked"))
        assertEquals("Memory is already locked.", LockSettings.said("Memory", DesktopWrite.Outcome.Done("Memory is already locked.")))
        assertEquals("Nothing changed. No library.", LockSettings.said("Memory", DesktopWrite.Outcome.Refused("No library.")))
        assertNotNull(LockSettings.failure(ApiError.NotFound))
        assertNull(LockSettings.failure(ApiError.BadToken))
        assertTrue(LockSettings.ASK_NOTE.contains("only asks"))
    }
}
