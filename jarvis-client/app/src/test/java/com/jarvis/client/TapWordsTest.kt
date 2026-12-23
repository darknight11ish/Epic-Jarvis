package com.jarvis.client

import com.jarvis.client.voice.HeardWord
import com.jarvis.client.voice.TapWords
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The same cases as the desktop's tests/tap-words.mjs. */
class TapWordsTest {
    private val words = listOf(HeardWord("Open", " "), HeardWord("cocoro", "."))

    @Test
    fun theBoxIsRebuiltAndOnlyTheNewestCopyChanges() {
        assertEquals("Open cocoro.", TapWords.rebuild("", words))
        assertEquals("note: Open Kokoro.",
            TapWords.swap("note: Open cocoro.", "Open cocoro.", "Open Kokoro."))
        assertNull(TapWords.swap("edited", "Open cocoro.", "x"))
        assertEquals("a b", TapWords.swap("a a", "a", "b"))
    }

    @Test
    fun whatThePcIsTold() {
        val heard = HeardWord("cocoro")
        assertEquals(TapWords.Change("fix", "cocoro", "Kokoro"), TapWords.change(heard, "Kokoro", false))
        val fixed = TapWords.picked(heard, "Kokora")
        assertEquals("cocoro", fixed.was)
        assertEquals(TapWords.Change("always", "cocoro", "Kokoro"), TapWords.change(fixed, "Kokoro", true))
        assertEquals("choosing what was heard is the undo",
            TapWords.Change("fix", "Kokora", "cocoro"), TapWords.change(fixed, "cocoro", false))
        assertEquals("", TapWords.picked(fixed, "cocoro").was)
        assertNull(TapWords.change(heard, "cocoro", false))
        assertNull(TapWords.change(heard, "", true))
    }

    @Test
    fun theListIsRead() {
        val view = TapWords.read(
            Json.parseToJsonElement(
                """{"ok":true,"enabled":false,"words":["Kokoro"],
                   "fixes":[{"id":"a","heard":"cocoro","meant":"Kokoro","times":2,"auto":true}]}""",
            ).jsonObject,
        )!!
        assertEquals(false, view.enabled)
        assertEquals(listOf("Kokoro"), view.words)
        assertEquals("cocoro → Kokoro (changes by itself)", view.fixes.single().line)
        assertNull(TapWords.read(Json.parseToJsonElement("""{"ok":true}""").jsonObject))
    }
}
