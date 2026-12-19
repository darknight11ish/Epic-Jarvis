package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.DesktopWrite
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.TrashSettings
import com.jarvis.client.net.TrashSettings.Keep
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Atlas's trash bin, the phone's half (2026-12-13): it reads the PC's list and
 * keep times and sends ONE change at a time with a body it builds itself.
 * Deleting for good and a shorter keep time raise ONE card on the PC; nothing
 * says "deleted" because of a tap.
 */
class TrashSettingsTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    private val answer = """{"ok": true, "title": "Trash", "count": 2, "bytes": 220,
        "size_words": "220 bytes", "truncated": false, "vault": "", "waiting": false,
        "items": [
          {"id": "t0a1b2c3d4e5f", "name": "Shopping.md", "type": "notes", "type_words": "Notes",
           "from": "your Obsidian vault: Shopping.md", "size_words": "120 bytes", "age_days": 3,
           "by_atlas": true, "keep": null, "said": "Goes in 27 days."},
          {"id": "v0123456789ab", "name": "Old.md", "type": "notes", "type_words": "Notes",
           "from": "", "size_words": "100 bytes", "age_days": 1, "by_atlas": false,
           "keep": "forever", "said": "Not put here by Atlas, so never deleted on its own."}],
        "keep": {"default": 30, "default_words": "30 days", "min": 1, "max": 3650,
          "types": [{"type": "notes", "words": "Notes", "keep": null},
                    {"type": "pictures", "words": "Pictures", "keep": 45},
                    {"type": "other", "words": "Other files", "keep": "forever"}]}}"""

    @Test
    fun theListAndKeepTimesAreReadWithThePcsOwnWords() {
        val v = TrashSettings.read(obj(answer))!!
        assertEquals(2, v.count)
        assertEquals("220 bytes", v.sizeWords)
        assertEquals(listOf("t0a1b2c3d4e5f", "v0123456789ab"), v.items.map { it.id })
        val first = v.items[0]
        assertEquals("3 days old", first.ageWords)
        assertTrue(first.byAtlas)
        assertNull("it follows its type", first.keep)
        assertEquals("Goes in 27 days.", first.said)
        assertFalse(v.items[1].byAtlas)
        assertEquals(Keep.Days(30), v.defaultKeep)
        assertEquals(listOf(null, Keep.Days(45), Keep.Forever), v.types.map { it.keep })
        assertFalse(v.waiting)
    }

    @Test
    fun anAnswerWithoutItemsIsNotAnEmptyTrash() {
        assertNull(TrashSettings.read(obj("""{"ok": true, "title": "Trash"}""")))
        assertNull(TrashSettings.read(null))
    }

    @Test
    fun eachBodyCarriesOnlyItsOwnFields() {
        assertEquals("""{"do":"restore","id":"t1"}""", TrashSettings.restoreBody("t1"))
        assertEquals("""{"do":"delete","ids":["t1","t2"]}""", TrashSettings.deleteBody(listOf("t1", "t2")))
        assertEquals("""{"do":"empty"}""", TrashSettings.emptyBody())
        assertEquals("""{"do":"keep","id":"t1","keep":"forever"}""", TrashSettings.keepItemBody("t1", Keep.Forever))
        assertEquals("""{"do":"keep","id":"t1","keep":"default"}""", TrashSettings.keepItemBody("t1", null))
        assertEquals("""{"do":"settings","default":60}""", TrashSettings.defaultBody(Keep.Days(60)))
        assertEquals("""{"do":"settings","types":{"pictures":"default"}}""", TrashSettings.typeBody("pictures", null))
        assertEquals("""{"do":"settings","types":{"notes":365}}""", TrashSettings.typeBody("notes", Keep.Days(365)))
    }

    @Test
    fun theChoicesShowTheTimeInForceEvenWhenItIsUnusual() {
        assertEquals(TrashSettings.CHOICES, TrashSettings.choicesWith(Keep.Days(30)))
        val with45 = TrashSettings.choicesWith(Keep.Days(45))
        assertTrue(Keep.Days(45) in with45)
        assertEquals(Keep.Forever, with45.last())
        assertEquals("1 year", TrashSettings.words(Keep.Days(365)))
        assertEquals("1 week", TrashSettings.words(Keep.Days(7)))
        assertEquals("Forever", TrashSettings.words(Keep.Forever))
        assertNull(TrashSettings.keepOf(null))
    }

    @Test
    fun aWaitingCardIsNeverSaidAsDone() {
        val w = TrashSettings.said(DesktopWrite.Outcome.Waiting("Waiting for your yes on the card."))
        assertTrue(w.startsWith("Waiting for your approval."))
        assertTrue(w.contains("unless you say yes"))
        assertEquals("Shopping.md is back.", TrashSettings.said(DesktopWrite.Outcome.Done("Shopping.md is back.")))
        assertTrue(TrashSettings.said(DesktopWrite.Outcome.Refused("No.")).startsWith("Nothing changed."))
        assertNotNull(TrashSettings.failure(ApiError.NotFound))
    }
}
