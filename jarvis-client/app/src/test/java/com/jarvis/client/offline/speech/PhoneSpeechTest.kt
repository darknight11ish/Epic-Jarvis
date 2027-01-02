package com.jarvis.client.offline.speech

import com.jarvis.client.localai.LocalAiFlagStore
import com.jarvis.client.localai.PhoneFallbackWords
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

private typealias E = PhoneSpeechSettings.Engine

/**
 * Hearing the owner on this phone while the PC is off (2026-12-14). These hold
 * the narrow shape of the exception to "a client must not do speech-to-text":
 * PC away, talk button, unlocked phone, on-device only, nothing sent.
 */
class PhoneSpeechTest {

    private class Flags : LocalAiFlagStore {
        val values = mutableMapOf<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean) = values[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) { values[key] = value }
    }

    @Test
    fun theSettingShipsOnWithAtlassOwnModelAndKeepsEachChoice() {
        val flags = Flags()
        val s = PhoneSpeechSettings(flags)
        assertEquals(E.PHONE_MODEL, s.engine)
        s.setEngine(E.ANDROID_OFFLINE)
        assertEquals(E.ANDROID_OFFLINE, PhoneSpeechSettings(flags).engine)
        s.setEngine(E.PC_ONLY)
        assertEquals(E.PC_ONLY, s.engine)
        // Turning it back on remembers nothing wrong: the last engine named wins.
        s.setEngine(E.PHONE_MODEL)
        assertEquals(E.PHONE_MODEL, s.engine)
    }

    @Test
    fun onlyTheTalkButtonOnAnUnlockedPhoneWithThePcAwayIsHeardHere() {
        val r = PhoneSpeechRules
        assertEquals(PhoneSpeechRules.Verdict.PHONE, r.verdict(E.PHONE_MODEL, talkButton = true, unlockedAtPress = true, pcAway = true))
        assertEquals(PhoneSpeechRules.Verdict.PHONE, r.verdict(E.ANDROID_OFFLINE, true, true, true))
        // The PC is up: it always writes the words, whatever the setting.
        assertEquals(PhoneSpeechRules.Verdict.PC, r.verdict(E.ANDROID_OFFLINE, true, true, pcAway = false))
        // "Hey Atlas", Live and hands-free never reach the phone's own speech.
        assertEquals(PhoneSpeechRules.Verdict.PC, r.verdict(E.PHONE_MODEL, talkButton = false, unlockedAtPress = true, pcAway = true))
        // Nobody checks the voice with the PC away, so a locked phone is refused.
        assertEquals(PhoneSpeechRules.Verdict.LOCKED, r.verdict(E.PHONE_MODEL, true, unlockedAtPress = false, pcAway = true))
        // Off is off.
        assertEquals(PhoneSpeechRules.Verdict.PC, r.verdict(E.PC_ONLY, true, true, true))
        assertFalse(r.micWithoutLink(E.PC_ONLY))
        assertTrue(r.micWithoutLink(E.PHONE_MODEL))
    }

    @Test
    fun theSettingIsChangedOnlyByWholeSentences() {
        val c = PhoneSpeechCommand
        assertEquals(PhoneSpeechCommand.Asked.Use(E.ANDROID_OFFLINE), c.parse("Use Android speech when my PC is off."))
        assertEquals(PhoneSpeechCommand.Asked.Use(E.PHONE_MODEL), c.parse("use Atlas’s speech when my PC is off"))
        assertEquals(PhoneSpeechCommand.Asked.Use(E.PC_ONLY), c.parse("please don't hear me on this phone"))
        assertEquals(PhoneSpeechCommand.Asked.Ask, c.parse("How do you hear me when my PC is off?"))
        for (ordinary in listOf(
            "what is android speech recognition",
            "use android speech to write an essay about my pc",
            "how do you hear me",
            "",
        )) assertNull(ordinary, c.parse(ordinary))
    }

    @Test
    fun aPhoneModelAnswerIsSpokenAsThePhonesNeverAsAtlasOnThePc() {
        val chat = PhoneFallbackWords.PREFIX + "Paris is the capital of France."
        assertEquals("From this phone: Paris is the capital of France.", PhoneSpeechWords.spoken(chat))
        val tool = "Asked this phone's Clock app for a 10 minutes timer."
        assertEquals(tool, PhoneSpeechWords.spoken(tool))
    }

    @Test
    fun androidsRecognizerIsOnlyEverTheOnDeviceOneAndNeverOpensTheMicrophone() {
        val src = source("AndroidOfflineSpeech.kt")
        assertTrue(src.contains("createOnDeviceSpeechRecognizer("))
        assertFalse("the server-capable recognizer", Regex("""createSpeechRecognizer\(""").containsMatchIn(src))
        // The clip already recorded is fed in; Android never records on its own.
        assertTrue(src.contains("EXTRA_AUDIO_SOURCE"))
        assertFalse(src.contains("triggerModelDownload"))
    }

    @Test
    fun nothingInPhoneSpeechCanReachTheNetworkOrThePc() {
        val forbidden = listOf("http://", "https://", "OkHttp", "TokenStore", "X-Jarvis-Client", "JarvisApi", "utterance")
        val files = dir().listFiles().orEmpty().filter { it.name.endsWith(".kt") }
        assertTrue(files.size >= 2)
        for (file in files) {
            val text = file.readText()
            for (word in forbidden) assertFalse("${file.name} must contain no $word", text.contains(word))
        }
    }

    @Test
    fun theVoicePathHearsOnThePhoneOnlyThroughTheRules() {
        val session = File(dir().parentFile.parentFile, "voice/VoiceSession.kt").readText()
        val away = session.substringAfter("private suspend fun awayTurn(").substringBefore("private suspend fun answer(")
        assertTrue(away.contains("rules.verdict("))
        assertTrue(away.contains("speaker.speakOnDevice("))
        // It never sends the clip or the words anywhere.
        for (never in listOf("api.", "chat(", "utterance")) assertFalse(never, away.contains(never))
    }

    /** Bug audit 8: one old Stop kept every later PC-off answer silent. */
    @Test
    fun anOldStopIsClearedWhenThePhonesOwnTurnBeginsAndNotJustBeforeItSpeaks() {
        val session = File(dir().parentFile.parentFile, "voice/VoiceSession.kt").readText()
        val away = session.substringAfter("private suspend fun awayTurn(").substringBefore("private suspend fun answer(")
        val arm = "if (!turn.silenced) speaker.arm()"
        assertTrue(away.contains(arm))
        assertTrue(away.indexOf(arm) < away.indexOf("phone.words("))
        // A Stop pressed while the phone thinks must hold: armed once only.
        assertFalse(away.substringAfter(arm).contains("speaker.arm()"))
        val line = session.substringAfter("suspend fun sayOnDevice(").substringBefore("suspend fun sayLineAfter(")
        assertTrue(line.indexOf("speaker.arm()") in 0 until line.indexOf("speaker.speakOnDevice("))
    }

    private fun dir(): File {
        var directory: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        val path = "jarvis-client/app/src/main/java/com/jarvis/client/offline/speech"
        while (directory != null && !File(directory, path).isDirectory) directory = directory.parentFile
        return File(requireNotNull(directory) { "$path not found" }, path)
    }

    private fun source(name: String) = File(dir(), name).readText()
}
