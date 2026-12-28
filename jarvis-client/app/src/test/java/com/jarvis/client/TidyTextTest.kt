package com.jarvis.client

import com.jarvis.client.net.TidyText
import com.jarvis.client.voice.Dictated
import com.jarvis.client.voice.Dictation
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Test

class TidyTextTest {
    private fun json(text: String) = Json.parseToJsonElement(text) as JsonObject

    @Test
    fun theChangesAreListedWithTheWordBeforeAComma() {
        val got = TidyText.read(
            200,
            json(
                """{"ok":true,"text":"I received it, ok.","said":"","parts":[
                {"t":"I "},{"o":"recieved","n":"received"},{"t":" it"},{"o":" ,","n":","},{"t":" ok"},{"o":"","n":"."}]}""",
            ),
        ) as TidyText.Result.Done
        assertEquals("I received it, ok.", got.text)
        assertEquals(
            listOf(
                TidyText.Change("recieved", "received"),
                TidyText.Change("it ,", "it,"),
                TidyText.Change("ok", "ok."),
            ),
            got.changes,
        )
    }

    @Test
    fun aRefusalIsThePcsOwnSentence() {
        assertEquals(TidyText.Result.No("No."), TidyText.read(200, json("""{"ok":false,"error":"No."}""")))
        assertEquals(TidyText.Result.No("Atlas could not do that (503)."), TidyText.read(503, null))
    }

    @Test
    fun aSpokenCommandIsNotWords() {
        assertEquals(Dictated.Command("shorter"), Dictation.read(true, true, "", "", "shorter"))
        assertEquals(Dictated.Words("hello"), Dictation.read(true, true, "hello", "", ""))
    }

    @Test
    fun theBodyCarriesTheCommandOnlyWhenThereIsOne() {
        assertEquals("""{"text":"a"}""", TidyText.body("a", null))
        assertEquals("""{"text":"a","how":"shorter"}""", TidyText.body("a", "shorter"))
    }
}
