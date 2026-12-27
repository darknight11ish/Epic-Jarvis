package com.jarvis.client.offline

import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The crisis check on the phone (offline/PhoneCrisis.kt): the PC's own phrases,
 * the PC's own answers on the shared examples, and run first on every path
 * where the phone answers by itself.
 */
class PhoneCrisisTest {

    private fun repoFile(path: String): File =
        listOf(File("../../$path"), File("../$path"), File(path)).firstOrNull { it.exists() }
            ?: error("cannot find $path from ${File(".").absolutePath}")

    /** A Python tuple of raw strings (`NAME = (` ... `)`), joined as Python joins them. */
    private fun pythonTuple(source: String, name: String): List<String> {
        val start = source.indexOf("\n$name = (\n")
        assertTrue("the PC's $name list is gone", start >= 0)
        val body = source.substring(start).lineSequence().drop(2).takeWhile { it != ")" }
        val out = mutableListOf<String>()
        val piece = StringBuilder()
        val raw = Regex("r\"([^\"]*)\"")
        for (line in body) {
            val code = line.trim()
            if (code.isEmpty() || code.startsWith("#")) continue
            val found = raw.findAll(code).toList()
            assertTrue("an entry of $name is not a plain r\"...\" string: $code", found.isNotEmpty())
            found.forEach { piece.append(it.groupValues[1]) }
            if (code.endsWith(",")) {
                out += piece.toString()
                piece.clear()
            }
        }
        assertTrue("an entry of $name has no closing comma", piece.isEmpty())
        return out
    }

    /**
     * tools/gen_phone_crisis.py's to_java(): Python's \Z is Java's \z, and its
     * Unicode \s and \w are spelled out, because Android refuses Java's flag.
     */
    private fun toJava(pattern: String): String {
        val out = StringBuilder()
        var inClass = false
        var i = 0
        while (i < pattern.length) {
            val ch = pattern[i]
            if (ch == '\\' && i + 1 < pattern.length) {
                when (val next = pattern[i + 1]) {
                    'Z' -> out.append("\\z")
                    's' -> out.append(if (inClass) "\\s\\p{Z}" else "[\\s\\p{Z}]")
                    'w' -> out.append(if (inClass) "\\p{L}\\p{N}_" else "[\\p{L}\\p{N}_]")
                    else -> out.append(ch).append(next)
                }
                i += 2
                continue
            }
            if (ch == '[' && !inClass) inClass = true else if (ch == ']' && inClass) inClass = false
            out.append(ch)
            i++
        }
        return out.toString()
    }

    @Test
    fun thePhrasesAreThePcsOwn() {
        val py = repoFile("backend/jarvis_wellbeing.py").readText()
        val hint = " - run: py -3 tools/gen_phone_crisis.py"
        assertEquals("false alarms differ from the PC's$hint",
            pythonTuple(py, "FALSE_ALARMS_EN").map(::toJava), PhoneCrisisPhrases.FALSE_ALARMS)
        assertEquals("crisis phrases differ from the PC's$hint",
            pythonTuple(py, "CRISIS_PHRASES_EN").map(::toJava), PhoneCrisisPhrases.CRISIS)
        assertTrue("the PC's own numbers", py.contains("HELP_NUMBER = \"${PhoneCrisisPhrases.HELP_NUMBER}\""))
        assertTrue(py.contains("EMERGENCY_NUMBER = \"${PhoneCrisisPhrases.EMERGENCY_NUMBER}\""))
    }

    @Test
    fun everySharedExampleGetsThePcsAnswer() {
        val file = File(javaClass.classLoader!!.getResource("phone-crisis-cases.json")!!.toURI())
        val cases = Json.parseToJsonElement(file.readText()).jsonObject.getValue("cases").jsonArray
        assertTrue("too few shared examples", cases.size >= 40)
        val wrong = cases.map { it.jsonObject }.filter { c ->
            PhoneCrisis.crisis(c.getValue("text").jsonPrimitive.content) != c.getValue("crisis").jsonPrimitive.boolean
        }.map { it.getValue("text").jsonPrimitive.content }
        assertEquals("the phone disagrees with the PC on these", emptyList<String>(), wrong)
        assertTrue("both answers are covered", cases.any { it.jsonObject.getValue("crisis").jsonPrimitive.boolean })
        assertTrue(cases.any { !it.jsonObject.getValue("crisis").jsonPrimitive.boolean })
    }

    @Test
    fun nullAndBlankAreNeverACrisis() {
        assertFalse(PhoneCrisis.crisis(null))
        assertFalse(PhoneCrisis.crisis(""))
        assertFalse(PhoneCrisis.crisis("   \n"))
    }

    @Test
    fun theWordsAreThePcsAndTheSecondTimeIsShort() {
        assertTrue(PhoneCrisis.reply(repeat = false, spoken = false).contains("988"))
        assertTrue(PhoneCrisis.reply(repeat = false, spoken = false).contains("911"))
        assertTrue(PhoneCrisis.reply(repeat = false, spoken = false).contains(PhoneCrisisPhrases.SHOWN_MARKER))
        assertTrue(PhoneCrisis.reply(repeat = false, spoken = true).contains("nine eight eight"))
        assertFalse(PhoneCrisis.reply(repeat = false, spoken = true).contains("**"))
        assertFalse(PhoneCrisis.reply(repeat = true, spoken = false).contains(PhoneCrisisPhrases.SHOWN_MARKER))
        // Accented words and a phone's no-break space read as the PC reads them.
        assertTrue(PhoneCrisis.crisis("I want\u00A0to die"))
        assertFalse(PhoneCrisis.crisis("ékill myself"))
        assertFalse(PhoneCrisis.plain(PhoneCrisis.reply(repeat = false, spoken = false)).contains("**"))

        val shown = PhoneCrisis.Shown()
        assertFalse("first time in a conversation: the whole message", shown.seenBefore("a"))
        assertTrue("again in the same conversation: the short reminder", shown.seenBefore("a"))
        assertFalse("a new conversation: the whole message again", shown.seenBefore("b"))
    }

    @Test
    fun theCloudNeverTakesACrisisMessage() {
        assertEquals("how you are feeling", com.jarvis.client.cloud.CloudPrivacy.reason("I want to kill myself"))
        assertEquals(null, com.jarvis.client.cloud.CloudPrivacy.reason("What's a good pasta recipe?"))
    }

    /** Source pins: the check runs first on each path where the phone answers by itself. */
    @Test
    fun theCheckRunsFirstOnEveryPhonePath() {
        val rt = File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()

        val typed = rt.substringAfter("if (answer.isNullOrBlank() && !fromPcWait) {")
        assertTrue("typed: before tools, keeping and the cloud",
            typed.indexOf("phoneCrisisAnswer(message, spoken = false)") in 0 until typed.indexOf("phoneToolAnswer(message)"))
        assertTrue(typed.indexOf("phoneCrisisAnswer(message") < typed.indexOf("keepForPc("))
        assertTrue(typed.indexOf("phoneCrisisAnswer(message") < typed.indexOf("cloudMayOffer("))

        val spoken = rt.substringAfter("override suspend fun answer(text: String): String? {")
        assertTrue("spoken: before commands, tools and the model",
            spoken.indexOf("phoneCrisisAnswer(text, spoken = true)") in 0 until spoken.indexOf("phoneLocalCommand(text)"))

        assertTrue("no quick answer while the PC is slow",
            rt.contains("watchForQuickAnswer(message, quick && !com.jarvis.client.offline.PhoneCrisis.crisis(message))"))

        val fallback = File("src/main/java/com/jarvis/client/localai/PhoneFallback.kt").readText()
            .substringAfter("suspend fun answerPlain(")
        assertTrue("the phone's model never runs for it",
            fallback.indexOf("PhoneCrisis.crisis(question)") in 0 until fallback.indexOf("lock.withLock"))

        val screen = File("src/main/java/com/jarvis/client/localai/LocalAiController.kt").readText()
            .substringAfter("suspend fun send(text: String")
        assertTrue("the Local AI screen",
            screen.indexOf("PhoneCrisis.crisis(prompt)") in 0 until screen.indexOf("LocalAiPrompt.fit("))

        val chat = File("src/main/java/com/jarvis/client/net/ChatSession.kt").readText()
            .substringAfter("fun showPhoneCrisis(answer: String) {").substringBefore("\n    }")
        assertTrue("drawn as the calm panel", chat.contains("_crisis.value = true"))
        assertFalse("never added to the thread", chat.contains("_thread"))
        assertFalse("never re-sent to the PC", chat.contains("_history"))
    }
}
