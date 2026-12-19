package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.MessagePins
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Pinned messages kept on the PC, on the phone (docs/JARVIS-API.md section
 * 18.8; the owner's ask of 2026-12-15). The pure half: the request bodies, the
 * fingerprint Home compares with the answer on screen, and the reading of the
 * PC's list and answers. The fingerprint vector is the SAME one
 * backend/test_message_pins.py holds, so the two sides cannot drift apart.
 *
 * Not proven here: the screens (Home's menu, History's Pin button, the Pinned
 * list) - this app has no local Android build, and CI is the first compiler.
 */
class MessagePinsTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    private val chat = "0b7e1c2a-3d4f-4a5b-8c6d-7e8f9a0b1c2d"

    @Test
    fun `the fingerprint matches the PC's for the same words`() {
        // backend/test_message_pins.py: _pin_match("Tomatoes go at the back.")
        assertEquals("dec6d00a34174999", MessagePins.match("Tomatoes go at the back."))
        // Space is squeezed first, so a different paragraph break is the same message.
        assertEquals("dec6d00a34174999", MessagePins.match("  Tomatoes  go\nat the back. "))
        assertEquals(16, MessagePins.match("x").length)
    }

    @Test
    fun `unicode whitespace is squeezed like the PC does`() {
        // The phone must use a plain, Android-safe character class here: the
        // inline (?U) flag Android's regex engine rejects crashed startup.
        assertEquals("a b", MessagePins.requestText("a\u00A0b"))
        assertEquals("a b", MessagePins.requestText("a\u2003\n b"))
        assertEquals(MessagePins.match("a b"), MessagePins.match("a\u00A0b"))
    }

    @Test
    fun `a long message is named by its first 2000 characters`() {
        val long = "word ".repeat(1500)
        assertEquals(MessagePins.MATCH, MessagePins.requestText(long).length)
        assertEquals(MessagePins.match(long), MessagePins.match(long + " and more at the end"))
    }

    @Test
    fun `a pin request names one message one way`() {
        val byNumber = obj(MessagePins.byNumber(chat, 3, true))
        assertEquals(setOf("id", "pinned", "idx"), byNumber.keys)
        assertEquals(3, byNumber["idx"]!!.jsonPrimitive.int)
        assertTrue(byNumber["pinned"]!!.jsonPrimitive.boolean)

        val byWords = obj(MessagePins.byWords(chat, "  Hello\n\nthere ", false))
        assertEquals(setOf("id", "pinned", "text", "role"), byWords.keys)
        assertEquals("Hello there", byWords["text"]!!.jsonPrimitive.content)
        assertEquals("assistant", byWords["role"]!!.jsonPrimitive.content)
        assertFalse(byWords["pinned"]!!.jsonPrimitive.boolean)
    }

    @Test
    fun `the PC's list is read, and a bad row is dropped`() {
        val listing = MessagePins.listing(
            obj(
                """{"ok": true, "count": 2, "cap": 200, "why_not": "", "pins": [
                  {"id": "$chat", "idx": 3, "role": "assistant", "text": "Tomatoes go at the back.",
                   "title": "Garden", "at": 1765800000, "pinned_at": 1765800100, "match": "dec6d00a34174999"},
                  {"id": "no", "idx": 1, "role": "user", "text": "bad id"},
                  {"id": "$chat", "idx": -2, "role": "user", "text": "bad number"},
                  {"id": "$chat", "idx": 0, "role": "user", "text": "plan the garden"}
                ]}""",
            ),
        )!!
        assertTrue(listing.available)
        assertEquals(2, listing.pins.size)
        val first = listing.pins[0]
        assertEquals(3, first.idx)
        assertEquals("Garden", first.title)
        assertEquals(1765800000L, first.atSeconds)
        assertEquals("$chat#3", first.key)
        assertEquals(setOf(3, 0), listing.turnsOf(chat))
        assertFalse(listing.full)
        // Home's "is it pinned?": the answer on screen, by its own words.
        val key = MessagePins.matchKeyFor(chat, "Tomatoes   go at the back.")
        assertTrue(key in listing.matchKeys)
        assertEquals(first, MessagePins.pinFor(listing, key))
        // A row with no fingerprint is never matched by one.
        assertEquals(1, listing.matchKeys.size)
    }

    @Test
    fun `a hidden list, a full list and an older PC each read as themselves`() {
        val hidden = MessagePins.listing(obj("""{"ok": true, "hidden": true, "hidden_count": 4, "pins": []}"""))!!
        assertTrue(hidden.hidden)
        assertTrue(hidden.pins.isEmpty())
        val full = MessagePins.listing(obj("""{"ok": true, "count": 200, "cap": 200, "pins": []}"""))!!
        assertTrue(full.full)
        assertFalse(MessagePins.NOT_AVAILABLE.available)
        assertFalse(MessagePins.NOT_AVAILABLE.full)
        assertNull(MessagePins.listing(obj("""{"error": "no such route"}""")))
    }

    @Test
    fun `an opened chat says which of its turns are pinned`() {
        assertEquals(setOf(1, 4), MessagePins.pinnedTurns(obj("""{"pinned_turns": [4, 1, 4, "2", -1]}""")))
        assertTrue(MessagePins.pinnedTurns(obj("""{"turns": []}""")).isEmpty())
    }

    @Test
    fun `an answer is read, and a refusal is said in the PC's words`() {
        val ok = MessagePins.result(obj("""{"ok": true, "pinned": true, "idx": 5, "count": 3}"""), wanted = true)
        assertTrue(ok.ok)
        assertEquals(true, ok.pinned)
        assertEquals(5, ok.idx)
        assertEquals(MessagePins.DONE, ok.said)
        val off = MessagePins.result(obj("""{"ok": true, "pinned": false}"""), wanted = false)
        assertEquals(MessagePins.UNDONE, off.said)
        val full = MessagePins.result(
            obj("""{"ok": false, "error": "full", "message": "You can pin up to 200 messages. Unpin one to make room."}"""),
            wanted = true,
        )
        assertFalse(full.ok)
        assertEquals("full", full.code)
        assertTrue(full.said.contains("200"))
        val notKept = MessagePins.result(obj("""{"ok": false, "error": "not_kept"}"""), wanted = true)
        assertEquals("not_kept", notKept.code)
        assertTrue(notKept.said.contains("not kept"))
        assertEquals(MessagePins.ERROR_FALLBACK, MessagePins.result(null, wanted = true).said)
    }

    @Test
    fun `no word on screen says Jarvis`() {
        for (w in listOf(
            MessagePins.PIN, MessagePins.UNPIN, MessagePins.PINNED, MessagePins.DONE, MessagePins.UNDONE,
            MessagePins.ERROR_FALLBACK, MessagePins.HIDDEN, MessagePins.OLD_PC,
        )) {
            assertFalse(w, w.contains("Jarvis"))
        }
    }
}
