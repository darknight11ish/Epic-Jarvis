package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.VersionMatch
import com.jarvis.client.net.VersionMatch.Side
import com.jarvis.client.net.decodePendingRows
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's half of the phone and PC version check (net/VersionMatch.kt). */
class VersionMatchTest {

    private fun read(json: String): PendingItem {
        val rows = decodePendingRows(listOf(JarvisJson.parseToJsonElement(json)))
        assertEquals(0, rows.skipped)
        return rows.items.single()
    }

    @Test
    fun `an ordinary card has nothing this app cannot show`() {
        val item = read(
            """{"id": 1, "action": "x", "tier": "ask", "detail": "d", "prompt": "p",
               "created": 1.0, "risk": {}, "notice": {}, "replaces": false, "replaces_kind": null,
               "replaces_heading": "", "replaces_note": "", "raised": null, "hidden_bytes": []}""",
        )
        assertTrue(item.unknownFields.isEmpty())
    }

    @Test
    fun `a field from a newer PC is noticed, an empty one is not`() {
        val item = read("""{"id": "a", "action": "x", "second_picture": "p1", "later": null, "more": []}""")
        assertEquals(listOf("second_picture"), item.unknownFields)
    }

    @Test
    fun `a row cannot bring its own list`() {
        assertTrue(read("""{"id": "a", "action": "x", "unknown_fields": ["forged"]}""").unknownFields.isEmpty())
    }

    @Test
    fun `a new capability name means the PC is newer`() {
        assertEquals(setOf("story_desk"), VersionMatch.unknownCapabilities(setOf("memory", "story_desk")))
    }

    @Test
    fun `which side is older`() {
        assertEquals(Side.SAME, VersionMatch.side(phoneOlder = false, pcOlder = false))
        assertEquals(Side.PHONE_OLDER, VersionMatch.side(phoneOlder = true, pcOlder = false))
        assertEquals(Side.PC_OLDER, VersionMatch.side(phoneOlder = false, pcOlder = true))
        assertEquals(Side.BOTH, VersionMatch.side(phoneOlder = true, pcOlder = true))
        assertNull(VersionMatch.words(Side.SAME))
    }

    @Test
    fun `the PC's answer is read, and a silent one says nothing`() {
        fun parse(text: String) = VersionMatch.pcOlder(JarvisJson.parseToJsonElement(text) as JsonObject)
        assertEquals(true, parse("""{"ok": true, "pc_older": true}"""))
        assertEquals(false, parse("""{"ok": true, "pc_older": false}"""))
        assertNull(parse("""{"ok": true}"""))
    }

    @Test
    fun `the app's own list of addresses reaches the body`() {
        assertTrue("/api/approve" in BuildConfig.PHONE_ROUTES)
        assertTrue("/api/match" in BuildConfig.PHONE_ROUTES)
        val body = VersionMatch.body(listOf("/api/approve"), phoneOlder = true)
        assertEquals("""{"routes":["/api/approve"],"phone_older":true}""", body)
    }
}
