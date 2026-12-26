package com.jarvis.client

import com.jarvis.client.data.AppCommandWords
import com.jarvis.client.data.AppCommandWords.Asked
import com.jarvis.client.data.AppControl
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class AppCommandWordsTest {

    @Test
    fun `adding by words, typed or said, keeps the words as said`() {
        val birds = Asked.Add("record bird sounds for me", "Merlin", "Sound ID", "")
        for (said in listOf(
            "When I say record bird sounds for me, press Sound ID in Merlin",
            "hey atlas, when i say record bird sounds for me press Sound ID in Merlin.",
            "Add a command: when I say \"record bird sounds for me\", tap Sound ID in Merlin",
            "when I say record bird sounds for me, open Merlin and press Sound ID",
        )) {
            val got = AppCommandWords.parse(said) as Asked.Add
            assertEquals(said, birds.copy(phrase = got.phrase.lowercase()), got.copy(phrase = got.phrase.lowercase()))
        }
        assertEquals(
            Asked.Add("find that bird", "Merlin", "", "Start Sound ID"),
            AppCommandWords.parse("when I say find that bird, use the Start Sound ID shortcut in Merlin"),
        )
    }

    @Test
    fun `listing, removing and the switch, and nothing else`() {
        for (said in listOf("what are my commands?", "List my voice commands", "atlas, show me my saved commands")) {
            assertEquals(said, Asked.ListThem, AppCommandWords.parse(said))
        }
        assertEquals(
            Asked.Remove("record bird sounds"),
            AppCommandWords.parse("Forget the command record bird sounds."),
        )
        assertEquals(Asked.Switch(true), AppCommandWords.parse("turn on app control"))
        assertEquals(Asked.Switch(false), AppCommandWords.parse("please turn app control off"))
        assertEquals(Asked.IsItOn, AppCommandWords.parse("is app control on?"))
        for (said in listOf(
            "what commands can a Linux shell run",
            "forget what I said about the command line",
            "when I say jump you say how high",
            "how do I turn on app control",
            "",
        )) {
            assertNull(said, AppCommandWords.parse(said))
        }
    }

    @Test
    fun `an app is found by its own name only`() {
        val merlin = AppControl.AppEntry("edu.cornell.birds.merlin", "Merlin")
        assertEquals(merlin, AppCommandWords.appNamed("the Merlin app", listOf(merlin)))
        assertEquals(merlin, AppCommandWords.appNamed("merlin", listOf(merlin)))
        assertNull(AppCommandWords.appNamed("Mer", listOf(merlin)))
    }
}
