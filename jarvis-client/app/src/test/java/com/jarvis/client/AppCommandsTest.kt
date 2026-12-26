package com.jarvis.client

import com.jarvis.client.data.AppCommands
import com.jarvis.client.data.AppControl
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AppCommandsTest {

    private val merlin = AppControl.AppEntry("edu.cornell.birds.merlin", "Merlin")
    private val birds = AppCommands.Command("Record bird sounds for me", merlin.packageName, press = "Sound ID")

    @Test
    fun `only the whole saved phrase matches, however it is punctuated or led into`() {
        val list = listOf(birds)
        for (said in listOf(
            "Record bird sounds for me.",
            "hey atlas, record bird sounds for me",
            "Please record bird  sounds for me please",
            "Atlas can you record bird sounds for me?",
        )) {
            assertNotNull(said, AppCommands.match(said, list))
        }
        for (said in listOf(
            "record bird sounds",
            "why did Atlas record bird sounds for me yesterday",
            "",
        )) {
            assertNull(said, AppCommands.match(said, list))
        }
    }

    @Test
    fun `a command needs two words, a listed app, something to do, and a new phrase`() {
        val allowed = listOf(merlin)
        fun error(c: AppCommands.Command, have: List<AppCommands.Command> = emptyList()) =
            AppCommands.add(have, c, allowed).error
        assertNull(error(birds))
        assertEquals(AppCommands.TOO_SHORT, error(birds.copy(phrase = "record")))
        assertEquals(AppCommands.TOO_LONG, error(birds.copy(phrase = "a " + "b".repeat(90))))
        assertEquals(AppCommands.NEEDS_APP, error(birds.copy(packageName = "com.other.app")))
        assertEquals(AppCommands.NEEDS_ACTION, error(birds.copy(press = " ")))
        assertNull(error(birds.copy(press = "", shortcutId = "s", shortcutLabel = "Start Sound ID")))
        assertEquals(AppCommands.ALREADY_USED, error(birds.copy(phrase = "record BIRD sounds for me!"), listOf(birds)))
        val full = (1..AppCommands.MAX_COMMANDS).map { birds.copy(phrase = "command number $it") }
        assertEquals(AppCommands.TOO_MANY, error(birds, full))
    }

    @Test
    fun `saved commands read back as written, and anything broken reads as none`() {
        val list = listOf(birds, birds.copy(phrase = "identify that bird", press = "", shortcutId = "s", shortcutLabel = "Start Sound ID"))
        assertEquals(list, AppCommands.parseStored(AppCommands.storeJson(list)))
        for (bad in listOf(null, "", "nonsense", "[]", """{"v":2,"commands":[]}""",
            """{"v":1,"commands":[{"phrase":"two words","app":"bad","press":"x"}]}""",
            """{"v":1,"commands":[{"phrase":"two words","app":"com.a.b"}]}""")) {
            assertTrue("$bad", AppCommands.parseStored(bad).isEmpty())
        }
    }

    private fun control(text: String, clickable: Boolean = true, id: String = "") =
        AppControl.Control(id, text, "android.widget.Button", listOf(0, 0, 1, 1), clickable = clickable)

    @Test
    fun `the button is the one that says the words, and two that fit is never guessed`() {
        fun find(vararg c: AppControl.Control) = AppCommands.findButton(c.toList(), "sound id")
        val button = control("Sound ID")
        assertEquals(AppCommands.Button.Found(button), find(control("Photo ID"), button))
        assertEquals(AppCommands.Button.Found(button), find(control("Sound ID", clickable = false), button))
        val label = control("Sound ID", clickable = false)
        assertEquals(AppCommands.Button.Found(label), find(label, control("Photo ID")))
        val longer = control("Start Sound ID now")
        assertEquals(AppCommands.Button.Found(longer), find(control("Soundscape"), longer))
        assertEquals(AppCommands.Button.NotFound, find(control("Sounds"), control("ID")))
        assertEquals(AppCommands.Button.Several, find(control("Sound ID", id = "a"), control("Sound ID", id = "b")))
        assertEquals(AppCommands.Button.NotFound, AppCommands.findButton(listOf(button), "  "))
    }

    @Test
    fun `a shortcut request names the app, the shortcut and the words said, with no screen`() {
        val body = AppCommands.shortcutBody(listOf(merlin), merlin, "sound_id", "Start Sound ID", birds.phrase)
        assertTrue(body, body.contains("\"action\":\"shortcut\""))
        assertTrue(body, body.contains("\"why\":\"Record bird sounds for me\""))
        assertTrue(body, !body.contains("snapshot"))
    }
}
