package com.jarvis.client.localai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The Local AI switch by chat and by Live (2026-12-12): whole sentences only,
 * so an ordinary question about phones or models is never swallowed, and the
 * same parser feeds the typed box and the voice turn.
 */
class LocalAiCommandTest {

    @Test
    fun turningOnIsHeardInThePlainWaysPeopleSayIt() {
        for (said in listOf(
            "turn on the phone's model",
            "Turn on the phone’s model.",
            "turn on local AI",
            "Hey Atlas, turn on local ai",
            "please turn on the model on this phone",
            "can you switch on the phone model?",
            "enable on-device AI",
            "turn local ai on please",
            "use the phone's model when my PC is off",
        )) {
            assertEquals(said, LocalAiCommand.Change.ON, LocalAiCommand.command(said))
        }
    }

    @Test
    fun turningOffIsHeardInThePlainWaysPeopleSayIt() {
        for (said in listOf(
            "turn off the phone's model",
            "turn off local ai!",
            "Atlas: disable the local AI",
            "switch off the phone ai",
            "stop answering on my phone",
            "don't use the phone's model",
        )) {
            assertEquals(said, LocalAiCommand.Change.OFF, LocalAiCommand.command(said))
        }
    }

    @Test
    fun theStateQuestionIsAnsweredNotChanged() {
        for (said in listOf("is local ai on?", "Is the phone's model on", "is the model on my phone turned on?")) {
            assertEquals(said, LocalAiCommand.Change.ASK, LocalAiCommand.command(said))
        }
    }

    @Test
    fun ordinaryQuestionsStillGoToThePc() {
        for (said in listOf(
            null,
            "",
            "what is local ai",
            "turn on the lights",
            "turn on hands-free",
            "can my phone run a model?",
            "turn on the phone's model and tell me a joke",
            "how fast is the phone's model",
            "is my phone on",
        )) {
            assertNull(said, LocalAiCommand.command(said))
        }
    }

    @Test
    fun theWordsSayWhatTheSwitchDoesAndNeverPromiseTheMissingPowers() {
        assertTrue(LocalAiCommand.SAID_ON.contains("on now"))
        assertTrue(LocalAiCommand.SAID_ON.contains("no memory, files or tools"))
        assertTrue("ON must say where to add a model", LocalAiCommand.SAID_ON.contains("Import a model"))
        assertTrue(LocalAiCommand.SAID_OFF.contains("off now"))
        assertTrue(LocalAiCommand.stateLine(true).startsWith("Yes"))
        assertTrue(LocalAiCommand.stateLine(false).startsWith("No"))
        // Every line names the phrase that undoes it, so the owner is never stuck.
        assertTrue(LocalAiCommand.stateLine(true).contains("turn off the phone's model"))
        assertTrue(LocalAiCommand.stateLine(false).contains("turn on the phone's model"))
        assertEquals(LocalAiCommand.Change.OFF, LocalAiCommand.command("turn off the phone's model"))
        assertEquals(LocalAiCommand.Change.ON, LocalAiCommand.command("turn on the phone's model"))
        // The product's name only, never the old one.
        for (line in listOf(LocalAiCommand.SAID_ON, LocalAiCommand.SAID_OFF, LocalAiCommand.stateLine(true))) {
            assertFalse(line.contains("Jarvis"))
        }
    }

    @Test
    fun theTypedBoxLetsOnlyThePhonesOwnSentencesThroughWhileThePcIsDown() {
        assertTrue(PhoneLocalCommands.matches("turn on the phone's model"))
        assertTrue(PhoneLocalCommands.matches("read everything out loud"))
        assertFalse(PhoneLocalCommands.matches("what's the weather"))
        assertFalse(PhoneLocalCommands.matches(""))
    }

    @Test
    fun aWriteIsSeenByScreensThatDrawFromTheSwitch() {
        val values = mutableMapOf<String, Boolean>()
        val settings = LocalAiSettings(object : LocalAiFlagStore {
            override fun readBoolean(key: String, fallback: Boolean) = values[key] ?: fallback
            override fun writeBoolean(key: String, value: Boolean) {
                values[key] = value
            }
        })
        assertFalse("still ships off", settings.enabled)
        val before = LocalAiSettings.changes.value
        settings.setEnabled(true)
        assertTrue(settings.enabled)
        assertEquals(before + 1, LocalAiSettings.changes.value)
    }

    @Test
    fun bothChatBoxesAndTheVoiceTurnUseTheOneParser() {
        val root = generateSequence(File(System.getProperty("user.dir") ?: ".").absoluteFile) { it.parentFile }
            .first { File(it, "jarvis-client/app/src/main/java/com/jarvis/client").isDirectory }
        val base = File(root, "jarvis-client/app/src/main/java/com/jarvis/client")
        val home = File(base, "ui/screens/HomeScreen.kt").readText()
        assertEquals(2, Regex("""JarvisRuntime\.phoneLocalCommand\(text\)""").findAll(home).count())
        assertEquals(2, Regex("""PhoneLocalCommands\.matches\(text\)""").findAll(home).count())
        val voice = File(base, "voice/VoiceSession.kt").readText()
        assertTrue(voice.contains("LocalAiCommand.command(text)"))
        val runtime = File(base, "JarvisRuntime.kt").readText()
        assertTrue(runtime.contains("onLocalAiCommand = { change -> localAiCommand(change) }"))
    }
}
