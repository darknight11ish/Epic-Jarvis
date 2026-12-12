package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.VoiceStatus
import com.jarvis.client.net.VoiceStrict
import com.jarvis.client.net.VoiceTrainingLast
import com.jarvis.client.voice.StrictVoice
import com.jarvis.client.voice.VoiceTraining
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The stricter voice check on the phone: reading `/api/voice/status`, the
 * PC's answers to the two settings and the guided test, and the words.
 *
 * Every status and answer below is the PC's REAL output, from
 * `contract/phone-voice-cases.json` (tools/gen_phone_voice_cases.py runs
 * jarvis_speech.status() and jarvis_voice_enroll.stage() to make it). The
 * one exception is said where it is made: an older PC's status is a real
 * one with the three new flags taken OUT, which is what an older PC sends.
 */
class VoiceStrictTest {

    private val strict: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/phone-voice-cases.json")) {
            "contract/phone-voice-cases.json is missing - run tools/gen_phone_voice_cases.py"
        }.readText()
        (JarvisJson.parseToJsonElement(text) as JsonObject)["strict"]!!.jsonObject
    }

    private fun status(case: String): JsonObject = strict["status"]!!.jsonObject[case]!!.jsonObject

    private fun view(case: String) = VoiceStrict.parse(status(case))

    private fun answer(case: String): VoiceStrict.Answer {
        val a = strict["answers"]!!.jsonObject[case]!!.jsonObject
        return VoiceStrict.answer(a["status"]!!.jsonPrimitive.int, a["body"]!!.jsonObject)
    }

    private fun trainingLast(case: String): VoiceTrainingLast? =
        JarvisJson.decodeFromJsonElement(VoiceStatus.serializer(), status(case)).gate.training.last

    // ------------------------------------------------------------ reading --

    @Test
    fun `every real status reads both halves, and the talk-button half is unchanged`() {
        for (case in strict["status"]!!.jsonObject.keys) {
            val read = VoiceStrict.read(status(case))
            assertTrue(case, read is ApiResult.Ok)
            val (st, v) = (read as ApiResult.Ok).value
            // The same VoiceStatus the old typed read produced.
            assertEquals(case, JarvisJson.decodeFromJsonElement(VoiceStatus.serializer(), status(case)), st)
            assertTrue(case, v.rounds && v.settings && v.measure)
            assertTrue(case, v.strictness in setOf(VoiceStrict.VERY_STRICT, VoiceStrict.BALANCED))
        }
    }

    @Test
    fun `available false is not a status to show`() {
        val body = JsonObject(status("strong_untrained") + ("available" to JsonPrimitive(false)))
        val read = VoiceStrict.read(body)
        assertEquals(ApiResult.Failed(ApiError.NotAvailable), read)
    }

    @Test
    fun `an older PC - the three flags taken out of a real status - offers none of the new modes`() {
        val real = status("strong_untrained")
        val gate = real["gate"]!!.jsonObject
        val training = JsonObject(gate["training"]!!.jsonObject - setOf("rounds", "settings", "measure"))
        val older = JsonObject(real + ("gate" to JsonObject(gate + ("training" to training))))
        val v = VoiceStrict.parse(older)
        assertFalse(v.rounds)
        assertFalse(v.settings)
        assertFalse(v.measure)
        assertNull(StrictVoice.modelLine(v))
        assertEquals(StrictVoice.NOT_ON_THIS_PC, StrictVoice.blocker(VoiceStrict.STRICTNESS, VoiceStrict.BALANCED, v, null))
    }

    @Test
    fun `the settings, the models and the round words come from the PC`() {
        val v = view("trained_three_rounds")
        assertEquals(VoiceStrict.VERY_STRICT, v.strictness)
        assertEquals(VoiceStrict.PRIVATE_ON_SCREEN, v.privacy)
        assertTrue(v.voiceIsEnoughAllowed)
        assertEquals(2.0, v.minCommandSeconds, 0.0)
        assertEquals("strong", v.veryStrictModel)
        assertEquals("about two to three metres away, on a table", v.roundAsks[2])
        assertEquals(12, v.limits.maxClips)
        assertEquals(20, v.limits.measureMaxClips)
        assertEquals(80.0, v.limits.maxTotalSeconds, 0.0)
        assertEquals(listOf(VoiceStrict.Outlier(2, 5)), v.last!!.outliers)
    }

    @Test
    fun `the merged training contract carries four conditions, phrases, free speech and adaptation`() {
        val v = view("strong_untrained")
        assertEquals(listOf("close", "table", "noise", "room"), v.conditions.map { it.id })
        assertEquals(listOf("Close", "On a table, 2-3 m away", "With background noise", "Another room or time"),
            v.conditions.map { it.label })
        assertEquals("with the fan or the TV on, as it usually is", v.conditions[2].ask)
        assertEquals(4, v.limits.rounds)
        assertEquals(12, v.readPhrases.size)
        assertEquals("The blue boat floats slowly over the cold deep water.", v.readPhrases.first())
        assertEquals(3, v.freeSpeech.size)
        assertTrue(v.freeSpeech.first().text.startsWith("Introduce yourself in your own words"))
        assertEquals(10, v.freeSpeech.first().minSeconds)
        assertEquals(30, v.freeSpeech.first().maxSeconds)
        assertTrue(v.adaptation.available)
        assertEquals(0, v.adaptation.count)
        assertEquals(4, v.adaptation.perConditionCap)
        assertEquals(12, v.adaptation.totalCap)
        assertEquals("No Live additions yet.", v.adaptation.words)
        // An older PC has no material block: empty, never invented.
        val older = VoiceStrict.View()
        assertTrue(older.conditions.isEmpty())
        assertTrue(older.readPhrases.isEmpty())
        assertTrue(older.freeSpeech.isEmpty())
    }

    @Test
    fun `a held round and a waiting setting card are read`() {
        val held = view("round_held").session!!
        assertEquals(12, held.clips)
        assertEquals(listOf(1), held.rounds.map { it.round })
        assertEquals("close", held.rounds[0].condition)
        val waiting = view("setting_waiting")
        assertEquals("setting", waiting.pendingKind)
        assertEquals(VoiceStrict.PRIVACY, waiting.pendingSetting)
        assertEquals(VoiceStrict.VOICE_IS_ENOUGH, waiting.pendingValue)
        assertEquals(
            "Waiting for your approval to change this to \"Voice check is enough\". " +
                "Approve it on your PC or on this phone's Home screen.",
            StrictVoice.waitingLine(VoiceStrict.PRIVACY, waiting),
        )
        assertNull(StrictVoice.waitingLine(VoiceStrict.STRICTNESS, waiting))
    }

    // ----------------------------------------------------- the two settings --

    @Test
    fun `loosening is held on a stale link, tightening never is`() {
        val v = view("trained_three_rounds")
        val stale = "Not connected to the desktop, so this cannot be delivered."
        assertEquals(stale, StrictVoice.blocker(VoiceStrict.STRICTNESS, VoiceStrict.BALANCED, v, stale))
        assertEquals(stale, StrictVoice.blocker(VoiceStrict.PRIVACY, VoiceStrict.VOICE_IS_ENOUGH, v, stale))
        val b = view("balanced")
        assertNull(StrictVoice.blocker(VoiceStrict.STRICTNESS, VoiceStrict.VERY_STRICT, b, stale))
        val loose = view("voice_is_enough")
        assertNull(StrictVoice.blocker(VoiceStrict.PRIVACY, VoiceStrict.PRIVATE_ON_SCREEN, loose, stale))
    }

    @Test
    fun `voice is enough is only offered while very strict - as the PC itself refuses`() {
        val b = view("balanced")
        assertEquals(
            StrictVoice.PRIVACY_ONLY_VERY_STRICT,
            StrictVoice.blocker(VoiceStrict.PRIVACY, VoiceStrict.VOICE_IS_ENOUGH, b, null),
        )
        // ...and the PC's own answer when asked anyway.
        val refused = answer("privacy_while_balanced")
        assertEquals(409, refused.code)
        assertFalse(refused.accepted)
        assertEquals(
            "Private answers can only be read aloud while the voice check is very strict - make it very strict first.",
            StrictVoice.answerLine(refused),
        )
    }

    @Test
    fun `the setting bodies are the PC's own modes`() {
        assertEquals("{\"mode\":\"strictness\",\"value\":\"balanced\"}",
            VoiceStrict.settingBody(VoiceStrict.STRICTNESS, VoiceStrict.BALANCED))
        assertEquals("{\"mode\":\"privacy\",\"value\":\"voice_is_enough\"}",
            VoiceStrict.settingBody(VoiceStrict.PRIVACY, VoiceStrict.VOICE_IS_ENOUGH))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.STRICTNESS, VoiceStrict.BALANCED))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.PRIVACY, VoiceStrict.VOICE_IS_ENOUGH))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.STRICTNESS, VoiceStrict.VERY_STRICT))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.PRIVACY, VoiceStrict.PRIVATE_ON_SCREEN))
    }

    @Test
    fun `loosening answers 202 and is shown as waiting, never as done`() {
        for (case in listOf("strictness_loosen", "privacy_loosen")) {
            val a = answer(case)
            assertEquals(case, 202, a.code)
            assertTrue(case, a.pending)
            assertEquals(
                case,
                "Waiting for your approval. Approve it on your PC or on this phone's Home screen. " +
                    "Nothing changes until you do.",
                StrictVoice.answerLine(a),
            )
        }
    }

    @Test
    fun `tightening applies at once, in the PC's words`() {
        val a = answer("strictness_tighten")
        assertEquals(200, a.code)
        assertTrue(a.changed)
        assertFalse(a.pending)
        assertEquals("Done - that applies now.", StrictVoice.answerLine(a))
        assertEquals("It was already set that way.", StrictVoice.answerLine(answer("strictness_same")))
        val busy = answer("setting_card_waiting")
        assertEquals(409, busy.code)
        assertEquals(
            "A voice card is already waiting for approval - approve or deny that one first.",
            StrictVoice.answerLine(busy),
        )
    }

    @Test
    fun `how a setting card ended is said about the setting, not about a training`() {
        val changed = view("balanced").last
        assertEquals("Approved: \"Balanced\" is on now.", StrictVoice.lastLine(changed))
        assertEquals(
            "Approved: \"Balanced\" is on now.",
            VoiceTraining.lastLine(trainingLast("balanced"), changed),
        )
        val denied = view("loosen_denied").last
        // "You said no" names what stays: very strict, read from the view...
        assertEquals(
            "You said no, so \"Very strict\" stays.",
            VoiceTraining.lastLine(trainingLast("loosen_denied"), denied, view("loosen_denied")),
        )
        // ...or, with no view, the other of the two choices.
        assertEquals("You said no, so \"Very strict\" stays.", StrictVoice.lastLine(denied))
        // Without the strict half the old line would have said "Last training".
        assertEquals("Last training was denied on the card. Nothing changed.",
            VoiceTraining.lastLine(trainingLast("loosen_denied")))
    }

    @Test
    fun `the last setting card is said in the desktop's words, memory included`() {
        fun last(setting: String, value: String, outcome: String) =
            VoiceStrict.Last(outcome = outcome, setting = setting, value = value)
        assertEquals(
            "Approved: \"Voice check is enough\" is on now.",
            StrictVoice.lastLine(view("voice_is_enough").last),
        )
        assertEquals(
            "Approved: \"Read aloud\" is on now.",
            StrictVoice.lastLine(last(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ALOUD, "setting_changed")),
        )
        assertEquals(
            "You said no, so \"Stay on screen\" stays.",
            StrictVoice.lastLine(last(VoiceStrict.PRIVACY, VoiceStrict.VOICE_IS_ENOUGH, "denied")),
        )
        assertEquals(
            "You said no, so \"Keep on screen\" stays.",
            StrictVoice.lastLine(last(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ALOUD, "denied")),
        )
        assertEquals(
            "You said no, so \"Keep on screen\" stays.",
            StrictVoice.lastLine(
                last(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ALOUD, "denied"),
                view("trained_three_rounds").copy(memory = VoiceStrict.MEMORY_ON_SCREEN),
            ),
        )
        for (setting in listOf(VoiceStrict.STRICTNESS, VoiceStrict.PRIVACY, VoiceStrict.MEMORY)) {
            assertEquals(
                "Nobody answered the card in time, so nothing changed.",
                StrictVoice.lastLine(last(setting, "x", "timed_out")),
            )
            assertEquals(
                "You made it stricter while the card waited, so approving it changed nothing.",
                StrictVoice.lastLine(last(setting, "x", "withdrawn")),
            )
        }
    }

    @Test
    fun `the settings use the desktop's labels and details`() {
        assertEquals("How strict", StrictVoice.STRICTNESS_TITLE)
        assertEquals("Private answers asked by voice", StrictVoice.PRIVACY_TITLE)
        assertEquals("Answers that use what Jarvis remembers", StrictVoice.MEMORY_TITLE)
        assertEquals(
            listOf("Very strict (recommended)", "Balanced"),
            StrictVoice.STRICTNESS.map { it.label },
        )
        assertEquals(
            "Needs about 2 seconds of speech and a close match. Best at turning other people away; " +
                "now and then it may ask you to say it again. It tells your voice from other people's. " +
                "It cannot tell your voice from a recording or a copy of it.",
            StrictVoice.STRICTNESS[0].detail,
        )
        assertEquals(
            "Takes shorter commands (about 1.5 seconds) at a lower bar. You repeat yourself less, but " +
                "someone whose voice is close to yours gets in more easily. Private answers then always " +
                "stay on screen.",
            StrictVoice.STRICTNESS[1].detail,
        )
        assertEquals(
            listOf("Stay on screen (recommended)", "Voice check is enough"),
            StrictVoice.PRIVACY.map { it.label },
        )
        assertEquals(
            "When you ask by voice, answers from your email, calendar or notes are shown on screen, " +
                "not read aloud. Typing on your own PC or phone is not affected.",
            StrictVoice.PRIVACY[0].detail,
        )
        assertEquals(
            "Jarvis reads those answers aloud when your voice passes the very strict check. Anyone " +
                "near the speaker will hear them.",
            StrictVoice.PRIVACY[1].detail,
        )
        assertEquals(
            "\"Voice check is enough\" can only be chosen while the check is very strict.",
            StrictVoice.PRIVACY_ONLY_VERY_STRICT,
        )
        assertEquals(listOf("Read aloud (recommended)", "Keep on screen"), StrictVoice.MEMORY.map { it.label })
        assertEquals("Stay on screen", StrictVoice.label(VoiceStrict.PRIVACY, VoiceStrict.PRIVATE_ON_SCREEN))
    }

    @Test
    fun `both memory choices wait while voice check is enough`() {
        val loose = view("voice_is_enough")
        assertEquals(VoiceStrict.VOICE_IS_ENOUGH, loose.privacy)
        assertFalse(StrictVoice.settingOpen(VoiceStrict.MEMORY, loose))
        val note = "\"Voice check is enough\" already reads these answers aloud. Choose " +
            "\"Stay on screen\" above to use this setting."
        assertEquals(note, StrictVoice.MEMORY_WHILE_VOICE_IS_ENOUGH)
        // Both choices, tightening included, and whatever the link says.
        for (value in listOf(VoiceStrict.MEMORY_ALOUD, VoiceStrict.MEMORY_ON_SCREEN)) {
            assertEquals(value, note, StrictVoice.blocker(VoiceStrict.MEMORY, value, loose, null))
            assertEquals(value, note, StrictVoice.blocker(VoiceStrict.MEMORY, value, loose, "stale"))
            assertEquals(note, StrictVoice.blocker(VoiceStrict.MEMORY, value, loose.copy(memory = VoiceStrict.MEMORY_ON_SCREEN), null))
        }
        // The other two settings are not touched by it.
        assertTrue(StrictVoice.settingOpen(VoiceStrict.PRIVACY, loose))
        assertTrue(StrictVoice.settingOpen(VoiceStrict.STRICTNESS, loose))
        assertNull(StrictVoice.blocker(VoiceStrict.PRIVACY, VoiceStrict.PRIVATE_ON_SCREEN, loose, null))
        // Back on screen: the memory setting is open again.
        val onScreen = view("trained_three_rounds")
        assertTrue(StrictVoice.settingOpen(VoiceStrict.MEMORY, onScreen))
        assertNull(StrictVoice.blocker(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ON_SCREEN, onScreen, null))
    }

    @Test
    fun `cancelled and extra recordings are named as what they were`() {
        assertEquals(
            "The last training was cancelled. Nothing changed.",
            VoiceTraining.lastLine(trainingLast("cancelled"), view("cancelled").last),
        )
        val more = VoiceTraining.lastLine(trainingLast("trained_more"), view("trained_more").last)!!
        assertTrue(more, more.startsWith("Your extra recordings were approved and added: the voice print now has 38 samples."))
    }

    // ------------------------------------------------------ the model line --

    @Test
    fun `very strict on the small model says plainly it will turn the owner away far more often`() {
        val line = StrictVoice.modelLine(view("small_model_only"))!!
        assertTrue(line, line.contains("very strict will turn you away far more often"))
        assertTrue(line, line.contains("stronger one"))
        val none = StrictVoice.modelLine(view("no_model"))!!
        assertTrue(none, none.contains("far more often"))
        assertTrue(none, none.contains("No voice-ID model is installed"))
        assertNull(StrictVoice.modelLine(view("trained_three_rounds")))
    }

    // ------------------------------------------------ the guided repeat test --

    @Test
    fun `the guided test reads the desktop's twenty sentences, word for word`() {
        // One list for both apps (fit audit, 2026-09-24). Read from the
        // desktop's own file, found by walking up from the test's working
        // folder (Gradle runs unit tests in jarvis-client/app), like
        // WikiContractTest - so there is one copy, not two that drift.
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var found: java.io.File? = null
        while (dir != null && found == null) {
            val f = java.io.File(dir, "jarvis-desktop/src/voice-training.js")
            if (f.isFile) found = f
            dir = dir.parentFile
        }
        val js = requireNotNull(found) {
            "jarvis-desktop/src/voice-training.js not found above ${System.getProperty("user.dir")}"
        }.readText()
        val list = requireNotNull(
            // Since 2026-11-25 the desktop keeps the phrase as a `{p}` slot
            // (the copy follows the PC's reported phrase); this test compares
            // the phone's shipped phrase to the desktop's shipped one, so fill
            // the slot with that phrase before reading the sentences.
            Regex("""TEST_SENTENCE_TEMPLATES\s*=\s*Object\.freeze\(\[(.*?)\]\)""", RegexOption.DOT_MATCHES_ALL).find(js),
        ) { "TEST_SENTENCE_TEMPLATES not found in voice-training.js" }.groupValues[1]
            .replace("{p}", "Hey Atlas")
        val desktop = Regex(""""((?:[^"\\]|\\.)*)"""").findAll(list).map { it.groupValues[1] }.toList()
        assertEquals(20, desktop.size)
        assertEquals(desktop, StrictVoice.MEASURE_SENTENCES)
    }

    @Test
    fun `twenty test sentences, none of them a training sentence, each long enough`() {
        val s = StrictVoice.MEASURE_SENTENCES
        assertEquals(20, s.size)
        assertEquals(20, s.toSet().size)
        assertTrue(s.none { it in VoiceTraining.SENTENCES })
        for (line in s) {
            // Two to four seconds read aloud: 7 to 11 words.
            val words = line.split(" ").size
            assertTrue("$words words: $line", words in 7..11)
        }
    }

    @Test
    fun `the test's answer is read and said in plain words`() {
        val a = answer("measure")
        assertEquals(200, a.code)
        val m = a.measured!!
        assertEquals(20, m.clips)
        assertEquals(14, m.veryStrict.passed)
        assertEquals(3, m.veryStrict.tooShort)
        assertEquals(17, m.balanced.passed)
        assertTrue(m.strongModel)
        val lines = StrictVoice.measureLines(m)
        assertEquals("Very strict let 14 of your 20 sentences through; balanced let 17 of 20 through.", lines[0])
        assertEquals("So at very strict you would have to say it again about 3 in 10; at balanced, about 2 in 10.", lines[1])
        assertTrue(lines[2], lines[2].startsWith("3 sentences were too short for very strict"))
        // The same counts come back in the status, for the next visit. The
        // status keeps a REDUCED held_out (no numbers), so compare the counts
        // and only require that the PC's own held-out answer survived.
        val again = requireNotNull(view("measured").measureLast)
        assertEquals(m.copy(heldOut = null), again.copy(heldOut = null))
        assertNotNull(again.heldOut)
    }

    @Test
    fun `the held-out answer is shown in the PC's own words, per condition`() {
        val held = JarvisJson.parseToJsonElement(
            """
            {"available":false,"ok":true,
             "words":"Not enough held-out scores yet; no threshold was chosen.",
             "conditions":{
               "close":{"available":false,"owner_rows":20,"other_rows":0,
                        "why":"not enough measured rows for this condition (owner 20/10, other 0/10)"},
               "table":{"available":true,"frr":0.12,"far":0.03,"eer":0.08,"owner_rows":20,"other_rows":22}}}
            """.trimIndent(),
        ).jsonObject
        val lines = StrictVoice.heldOutLines(held)
        assertEquals("Not enough held-out scores yet; no threshold was chosen.", lines[0])
        assertTrue(lines[1], lines[1].startsWith("Close: not enough measured rows"))
        assertTrue(lines[2], lines[2].startsWith("On a table, 2-3 m away: your own voice would be refused 12%"))
        assertTrue(lines[2], lines[2].contains("other voices would get in 3%"))
        assertTrue(lines[2], lines[2].contains("equally likely at 8%"))
        assertTrue(StrictVoice.heldOutLines(null).isEmpty())
    }

    @Test
    fun `the test is sent in parts the PC will take, and the parts add up`() {
        // 20 clips of 5 s: 100 s, more than the 80 s one request may carry.
        val parts = StrictVoice.batches(List(20) { 5f })
        assertEquals(listOf(0..15, 16..19), parts)
        assertTrue(parts.all { r -> r.sumOf { 5.0 } <= 80.0 })
        assertEquals(listOf(0..19), StrictVoice.batches(List(20) { 3f }))
        assertEquals(listOf(0..1, 2..2), StrictVoice.batches(listOf(1f, 2f, 3f), maxClips = 2))
        val one = answer("measure").measured!!
        val both = StrictVoice.combine(listOf(one, one))!!
        assertEquals(28, both.veryStrict.passed)
        assertEquals(40, both.veryStrict.of)
        assertNull(StrictVoice.combine(listOf(one, null)))
        val refused = answer("measure_too_many")
        assertEquals(400, refused.code)
        assertNull(refused.measured)
    }

    @Test
    fun `how often, in words`() {
        assertEquals("never", StrictVoice.howOften(0.0))
        assertEquals("about 3 in 10", StrictVoice.howOften(0.3))
        assertEquals("about 1 in 20", StrictVoice.howOften(0.05))
        assertEquals("almost every time", StrictVoice.howOften(1.0))
    }

    @Test
    fun `the real-use repeat numbers`() {
        // A real status after nothing was said: no line, the PC keeps these in memory only.
        assertTrue(StrictVoice.repeatLines(view("trained_three_rounds")).isEmpty())
        val v = view("trained_three_rounds").copy(
            veryStrict = VoiceStrict.Counts(accepted = 16, refused = 3, tooShort = 1, refusedThenAccepted = 2),
        )
        assertEquals(
            listOf("At very strict: 16 commands let through; you had to say it again about 1 in 8 " +
                "(2 times). Turned away: 4, 1 of them too short."),
            StrictVoice.repeatLines(v),
        )
    }

    /**
     * A real status as a PC from before the sensitive-facts setting sends it
     * (`sensitive_memory` taken out), so these lines do not change when the
     * fixture is regenerated with the new field.
     */
    private fun noSensitive(case: String) = view(case).copy(sensitiveMemory = "")

    @Test
    fun `now line`() {
        val remembers = "; answers using what Atlas remembers are read aloud."
        assertEquals("Voice check: Very strict; private answers stay on screen$remembers",
            StrictVoice.nowLine(noSensitive("trained_three_rounds")))
        assertEquals("Voice check: Balanced; private answers stay on screen$remembers",
            StrictVoice.nowLine(noSensitive("balanced")))
        assertEquals("Voice check: Very strict; private answers may be read aloud.",
            StrictVoice.nowLine(noSensitive("voice_is_enough")))
        assertEquals("Voice check: Very strict; private answers stay on screen; answers using what " +
            "Atlas remembers stay on screen.",
            StrictVoice.nowLine(noSensitive("trained_three_rounds").copy(memory = VoiceStrict.MEMORY_ON_SCREEN)))
        // An older PC (no memory setting): the line says nothing about it.
        assertEquals("Voice check: Very strict; private answers stay on screen.",
            StrictVoice.nowLine(noSensitive("trained_three_rounds").copy(memory = "")))
    }

    @Test
    fun `the memory setting - aloud by default, keeping on screen is immediate, back to aloud asks`() {
        val v = view("trained_three_rounds")
        assertEquals(VoiceStrict.MEMORY_ALOUD, v.memory)
        assertTrue(StrictVoice.isCurrent(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ALOUD, v))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ON_SCREEN))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ALOUD))
        // Keeping on screen goes even on a stale link; back to aloud is held.
        assertNull(StrictVoice.blocker(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ON_SCREEN, v, "stale"))
        val onScreen = v.copy(memory = VoiceStrict.MEMORY_ON_SCREEN)
        assertEquals("stale", StrictVoice.blocker(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ALOUD, onScreen, "stale"))
        assertNull(StrictVoice.blocker(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ALOUD, onScreen, null))
        // An older PC does not offer it.
        assertEquals(StrictVoice.NOT_ON_THIS_PC,
            StrictVoice.blocker(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ON_SCREEN, v.copy(memory = ""), null))
        assertEquals("{\"mode\":\"memory\",\"value\":\"memory_on_screen\"}",
            VoiceStrict.settingBody(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ON_SCREEN))
        assertEquals("Keep on screen", StrictVoice.label(VoiceStrict.MEMORY, VoiceStrict.MEMORY_ON_SCREEN))
        assertNotNull(StrictVoice.label(VoiceStrict.STRICTNESS, VoiceStrict.VERY_STRICT))
    }

    // ------------------- sensitive saved facts (the owner's decision 13) --
    //
    // The phone voice fixture (tools/gen_phone_voice_cases.py) does not carry
    // `sensitive_memory` yet - the backend regenerates it. So these build the
    // field INTO a real status where they need it, the way an older PC's
    // status is made above by taking fields out.

    /** A real status with `gate.sensitive_memory` (and `gate.settings.sensitive_memory`) set. */
    private fun withSensitive(case: String, value: String, inSettings: Boolean = true): JsonObject {
        val s = status(case) - "gate"
        val gate = status(case)["gate"]!!.jsonObject
        val settings = gate["settings"]?.jsonObject.orEmpty() - "sensitive_memory"
        val newGate = gate - "sensitive_memory" - "settings" +
            ("sensitive_memory" to JsonPrimitive(value)) +
            ("settings" to JsonObject(if (inSettings) settings + ("sensitive_memory" to JsonPrimitive(value)) else settings))
        return JsonObject(s + ("gate" to JsonObject(newGate)))
    }

    /** A real status with no `sensitive_memory` anywhere - an older PC. */
    private fun withoutSensitive(case: String): JsonObject {
        val gate = status(case)["gate"]!!.jsonObject
        val settings = gate["settings"]?.jsonObject.orEmpty() - "sensitive_memory"
        return JsonObject(
            status(case) + ("gate" to JsonObject(gate - "sensitive_memory" + ("settings" to JsonObject(settings)))),
        )
    }

    @Test
    fun `the sensitive setting is read from the gate, and only when the PC reports it`() {
        val v = VoiceStrict.parse(withSensitive("trained_three_rounds", VoiceStrict.SENSITIVE_ON_SCREEN))
        assertEquals(VoiceStrict.SENSITIVE_ON_SCREEN, v.sensitiveMemory)
        assertEquals(
            VoiceStrict.SENSITIVE_ALOUD,
            VoiceStrict.parse(withSensitive("trained_three_rounds", VoiceStrict.SENSITIVE_ALOUD)).sensitiveMemory,
        )
        // An older PC: "" - the screen does not offer it.
        assertEquals("", VoiceStrict.parse(withoutSensitive("trained_three_rounds")).sensitiveMemory)
        assertEquals("", VoiceStrict.parse(withSensitive("trained_three_rounds", "")).sensitiveMemory)
        // A damaged value is the strict one, never "aloud".
        assertEquals(
            VoiceStrict.SENSITIVE_ON_SCREEN,
            VoiceStrict.parse(withSensitive("trained_three_rounds", "SENSITIVE_ALOUD!")).sensitiveMemory,
        )
        // The talk-button half still decodes with the field in it.
        assertTrue(VoiceStrict.read(withSensitive("trained_three_rounds", VoiceStrict.SENSITIVE_ALOUD)) is ApiResult.Ok)
    }

    @Test
    fun `the sensitive setting - on screen by default, on screen is immediate, reading aloud asks`() {
        val v = VoiceStrict.parse(withSensitive("trained_three_rounds", VoiceStrict.SENSITIVE_ON_SCREEN))
        assertTrue(StrictVoice.isCurrent(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ON_SCREEN, v))
        assertFalse(StrictVoice.isCurrent(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ALOUD, v))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ALOUD))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ON_SCREEN))
        // Read aloud is held on a stale link; keeping on screen never is.
        assertEquals("stale", StrictVoice.blocker(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ALOUD, v, "stale"))
        assertNull(StrictVoice.blocker(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ALOUD, v, null))
        val aloud = v.copy(sensitiveMemory = VoiceStrict.SENSITIVE_ALOUD)
        assertNull(StrictVoice.blocker(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ON_SCREEN, aloud, "stale"))
        // It holds even under "voice check is enough", so it is never greyed for that.
        assertTrue(StrictVoice.settingOpen(VoiceStrict.SENSITIVE_MEMORY, aloud.copy(privacy = VoiceStrict.VOICE_IS_ENOUGH)))
        assertNull(
            StrictVoice.blocker(
                VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ON_SCREEN,
                aloud.copy(privacy = VoiceStrict.VOICE_IS_ENOUGH), null,
            ),
        )
        // An older PC does not offer it.
        assertEquals(
            StrictVoice.NOT_ON_THIS_PC,
            StrictVoice.blocker(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ON_SCREEN, v.copy(sensitiveMemory = ""), null),
        )
        // A card for it already waiting.
        val waiting = v.copy(pendingKind = "setting", pendingSetting = VoiceStrict.SENSITIVE_MEMORY,
            pendingValue = VoiceStrict.SENSITIVE_ALOUD)
        assertEquals(
            "A card for this is already waiting. " + com.jarvis.client.net.Approvals.WHERE,
            StrictVoice.blocker(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ALOUD, waiting, null),
        )
        assertEquals(
            "Waiting for your approval to change this to \"Read aloud\". " + com.jarvis.client.net.Approvals.WHERE,
            StrictVoice.waitingLine(VoiceStrict.SENSITIVE_MEMORY, waiting),
        )
        // The body is the PC's own mode, and nothing but this setting's two values goes in it.
        assertEquals(
            "{\"mode\":\"sensitive_memory\",\"value\":\"sensitive_aloud\"}",
            VoiceStrict.settingBody(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ALOUD),
        )
        assertEquals(
            "{\"mode\":\"sensitive_memory\",\"value\":\"sensitive_on_screen\"}",
            VoiceStrict.settingBody(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ON_SCREEN),
        )
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.MEMORY_ALOUD) }.isFailure)
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.MEMORY, VoiceStrict.SENSITIVE_ALOUD) }.isFailure)
        assertTrue(runCatching { VoiceStrict.settingBody("sensitive", VoiceStrict.SENSITIVE_ALOUD) }.isFailure)
    }

    @Test
    fun `the sensitive plate uses the contract's words`() {
        assertEquals("Answers that use sensitive saved facts", StrictVoice.SENSITIVE_MEMORY_TITLE)
        assertEquals(
            listOf("Keep on screen (recommended)", "Read aloud"),
            StrictVoice.SENSITIVE_MEMORY.map { it.label },
        )
        assertEquals(
            listOf(VoiceStrict.SENSITIVE_ON_SCREEN, VoiceStrict.SENSITIVE_ALOUD),
            StrictVoice.SENSITIVE_MEMORY.map { it.value },
        )
        assertEquals(
            "Answers that use a saved fact about your health, money, passwords or other people's " +
                "private details are shown, not read aloud.",
            StrictVoice.SENSITIVE_MEMORY[0].detail,
        )
        assertEquals(
            "Those answers are read aloud when your voice passes the check. Anyone near the speaker will " +
                "hear them.",
            StrictVoice.SENSITIVE_MEMORY[1].detail,
        )
        assertEquals("Keep on screen", StrictVoice.label(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ON_SCREEN))
        assertEquals("Read aloud", StrictVoice.label(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ALOUD))
        // The last setting card, in the same shape as the others.
        fun last(value: String, outcome: String) =
            VoiceStrict.Last(outcome = outcome, setting = VoiceStrict.SENSITIVE_MEMORY, value = value)
        assertEquals("Approved: \"Read aloud\" is on now.",
            StrictVoice.lastLine(last(VoiceStrict.SENSITIVE_ALOUD, "setting_changed")))
        assertEquals("You said no, so \"Keep on screen\" stays.",
            StrictVoice.lastLine(last(VoiceStrict.SENSITIVE_ALOUD, "denied")))
        assertEquals("You made it stricter while the card waited, so approving it changed nothing.",
            StrictVoice.lastLine(last(VoiceStrict.SENSITIVE_ALOUD, "withdrawn")))
    }

    @Test
    fun `memories kept on screen - the sensitive plate says that already covers it`() {
        val note = "\"Keep on screen\" above already keeps these answers on screen."
        assertEquals(note, StrictVoice.SENSITIVE_COVERED_BY_MEMORY)
        val v = VoiceStrict.parse(withSensitive("trained_three_rounds", VoiceStrict.SENSITIVE_ALOUD))
        assertEquals(VoiceStrict.PRIVATE_ON_SCREEN, v.privacy)
        val covered = v.copy(memory = VoiceStrict.MEMORY_ON_SCREEN)
        assertEquals(note, StrictVoice.plateNote(VoiceStrict.SENSITIVE_MEMORY, covered))
        // Still open: it takes over if the memory choice changes.
        assertTrue(StrictVoice.settingOpen(VoiceStrict.SENSITIVE_MEMORY, covered))
        assertNull(StrictVoice.blocker(VoiceStrict.SENSITIVE_MEMORY, VoiceStrict.SENSITIVE_ON_SCREEN, covered, null))
        // Only on the sensitive plate.
        assertNull(StrictVoice.plateNote(VoiceStrict.MEMORY, covered))
        assertNull(StrictVoice.plateNote(VoiceStrict.PRIVACY, covered))
        // CONTROL: memories read aloud - this choice is what holds them back.
        assertNull(StrictVoice.plateNote(VoiceStrict.SENSITIVE_MEMORY, v.copy(memory = VoiceStrict.MEMORY_ALOUD)))
        // CONTROL: "voice check is enough" makes the memory choice moot, so it covers nothing.
        assertNull(
            StrictVoice.plateNote(
                VoiceStrict.SENSITIVE_MEMORY,
                covered.copy(privacy = VoiceStrict.VOICE_IS_ENOUGH),
            ),
        )
        // The memory plate's own note is unchanged.
        assertEquals(
            StrictVoice.MEMORY_WHILE_VOICE_IS_ENOUGH,
            StrictVoice.plateNote(VoiceStrict.MEMORY, covered.copy(privacy = VoiceStrict.VOICE_IS_ENOUGH)),
        )
    }

    @Test
    fun `the now line names the sensitive setting, even under voice check is enough`() {
        val v = VoiceStrict.parse(withSensitive("trained_three_rounds", VoiceStrict.SENSITIVE_ON_SCREEN))
        assertEquals(
            "Voice check: Very strict; private answers stay on screen; answers using what Atlas remembers " +
                "are read aloud; answers using sensitive saved facts stay on screen.",
            StrictVoice.nowLine(v),
        )
        assertEquals(
            "Voice check: Very strict; private answers may be read aloud; answers using sensitive saved " +
                "facts are read aloud.",
            StrictVoice.nowLine(VoiceStrict.parse(withSensitive("voice_is_enough", VoiceStrict.SENSITIVE_ALOUD))),
        )
    }

    @Test
    fun `the voice check screen shows the fourth plate only when the PC reports it`() {
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var screen: java.io.File? = null
        while (dir != null && screen == null) {
            screen = java.io.File(dir, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/VoiceCheckScreen.kt")
                .takeIf { it.isFile }
            dir = dir.parentFile
        }
        val src = requireNotNull(screen).readText()
        val at = src.indexOf("if (strict.sensitiveMemory.isNotBlank()) {")
        assertTrue(at >= 0)
        val block = src.substring(at, at + 500)
        assertTrue(block, block.contains("title = StrictVoice.SENSITIVE_MEMORY_TITLE"))
        assertTrue(block, block.contains("setting = VoiceStrict.SENSITIVE_MEMORY"))
        assertTrue(block, block.contains("choices = StrictVoice.SENSITIVE_MEMORY"))
    }

    // ------------------------------------------ hands-free ("Hey Atlas") --
    //
    // The owner's decision, 2026-09-24: a question started with "Hey Atlas"
    // is as trusted as the talk button by default, with a fifth setting to
    // make it stricter. The fixture carries it (the backend's own statuses).

    /** A real status with `hands_free` set to [value] in the gate and its settings, or taken out (null). */
    private fun withHandsFree(case: String, value: String?): JsonObject {
        val gate = status(case)["gate"]!!.jsonObject
        val settings = gate["settings"]?.jsonObject.orEmpty() - "hands_free"
        val add: Map<String, JsonPrimitive> =
            if (value == null) emptyMap() else mapOf("hands_free" to JsonPrimitive(value))
        val newGate = gate - "hands_free" - "settings" + add + ("settings" to JsonObject(settings + add))
        return JsonObject(status(case) + ("gate" to JsonObject(newGate)))
    }

    @Test
    fun `hands-free is read from the PC's real status, and only when the PC reports it`() {
        assertEquals(VoiceStrict.SAME_AS_BUTTON, view("trained_three_rounds").handsFree)
        assertEquals(VoiceStrict.BUTTON_ONLY, view("hands_free_button_only").handsFree)
        assertEquals(VoiceStrict.BUTTON_ONLY, view("hands_free_back_denied").handsFree)
        assertEquals(VoiceStrict.SAME_AS_BUTTON, view("hands_free_back_approved").handsFree)
        // An older PC: "" - the screen does not offer it.
        assertEquals("", VoiceStrict.parse(withHandsFree("trained_three_rounds", null)).handsFree)
        // A damaged value is the strict one, never "same as the button".
        assertEquals(
            VoiceStrict.BUTTON_ONLY,
            VoiceStrict.parse(withHandsFree("trained_three_rounds", "everyone")).handsFree,
        )
        // The talk-button half still decodes with the field in it.
        assertTrue(VoiceStrict.read(status("hands_free_button_only")) is ApiResult.Ok)
    }

    @Test
    fun `hands-free - only the button is at once, going back asks and is held on a stale link`() {
        val same = view("trained_three_rounds")
        val strictOnly = view("hands_free_button_only")
        assertTrue(StrictVoice.isCurrent(VoiceStrict.HANDS_FREE, VoiceStrict.SAME_AS_BUTTON, same))
        assertTrue(StrictVoice.isCurrent(VoiceStrict.HANDS_FREE, VoiceStrict.BUTTON_ONLY, strictOnly))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE, VoiceStrict.SAME_AS_BUTTON))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE, VoiceStrict.BUTTON_ONLY))
        // Only the talk button: never held, even on a stale link.
        assertNull(StrictVoice.blocker(VoiceStrict.HANDS_FREE, VoiceStrict.BUTTON_ONLY, same, "stale"))
        // Back to the default: held on a stale link, sent on a live one.
        assertEquals("stale", StrictVoice.blocker(VoiceStrict.HANDS_FREE, VoiceStrict.SAME_AS_BUTTON, strictOnly, "stale"))
        assertNull(StrictVoice.blocker(VoiceStrict.HANDS_FREE, VoiceStrict.SAME_AS_BUTTON, strictOnly, null))
        // An older PC does not offer it.
        assertEquals(
            StrictVoice.NOT_ON_THIS_PC,
            StrictVoice.blocker(VoiceStrict.HANDS_FREE, VoiceStrict.BUTTON_ONLY, same.copy(handsFree = ""), null),
        )
        // A card for it already waiting.
        val waiting = strictOnly.copy(pendingKind = "setting", pendingSetting = VoiceStrict.HANDS_FREE,
            pendingValue = VoiceStrict.SAME_AS_BUTTON)
        assertEquals(
            "A card for this is already waiting. " + com.jarvis.client.net.Approvals.WHERE,
            StrictVoice.blocker(VoiceStrict.HANDS_FREE, VoiceStrict.SAME_AS_BUTTON, waiting, null),
        )
        assertEquals(
            "Waiting for your approval to change this to \"Same as the talk button\". " +
                com.jarvis.client.net.Approvals.WHERE,
            StrictVoice.waitingLine(VoiceStrict.HANDS_FREE, waiting),
        )
        // The body is the PC's own mode, with only this setting's two values.
        assertEquals(
            "{\"mode\":\"hands_free\",\"value\":\"button_only\"}",
            VoiceStrict.settingBody(VoiceStrict.HANDS_FREE, VoiceStrict.BUTTON_ONLY),
        )
        assertEquals(
            "{\"mode\":\"hands_free\",\"value\":\"same_as_button\"}",
            VoiceStrict.settingBody(VoiceStrict.HANDS_FREE, VoiceStrict.SAME_AS_BUTTON),
        )
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.HANDS_FREE, VoiceStrict.MEMORY_ALOUD) }.isFailure)
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.MEMORY, VoiceStrict.BUTTON_ONLY) }.isFailure)
        // The PC's REAL answers: at once, then the card.
        val tightened = answer("hands_free_button_only")
        assertTrue(tightened.accepted && tightened.changed && !tightened.pending)
        assertEquals("Done - that applies now.", StrictVoice.answerLine(tightened))
        val asked = answer("hands_free_back_waiting")
        assertTrue(asked.accepted && asked.pending)
        assertEquals(202, asked.code)
    }

    @Test
    fun `the hands-free plate uses the agreed words, the same as the desktop's`() {
        assertEquals("Hands-free (\"Hey Atlas\")", StrictVoice.HANDS_FREE_TITLE)
        assertEquals(
            listOf("Same as the talk button (default)", "Only trust the talk button"),
            StrictVoice.HANDS_FREE.map { it.label },
        )
        assertEquals(
            listOf(VoiceStrict.SAME_AS_BUTTON, VoiceStrict.BUTTON_ONLY),
            StrictVoice.HANDS_FREE.map { it.value },
        )
        assertEquals(
            "A question started with \"Hey Atlas\" is trusted like one where you press the button.",
            StrictVoice.HANDS_FREE[0].detail,
        )
        assertEquals(
            "Hey Atlas still works, but it cannot teach Jarvis facts without a card, and memory or private " +
                "answers stay on screen. Safer if a recording of your voice could be played near the microphone.",
            StrictVoice.HANDS_FREE[1].detail,
        )
        assertEquals("Same as the talk button", StrictVoice.label(VoiceStrict.HANDS_FREE, VoiceStrict.SAME_AS_BUTTON))
        assertEquals("Only trust the talk button", StrictVoice.label(VoiceStrict.HANDS_FREE, VoiceStrict.BUTTON_ONLY))
        // The last setting card, in the same shape as the others - one from the PC's real status.
        assertEquals(
            "You said no, so \"Only trust the talk button\" stays.",
            StrictVoice.lastLine(view("hands_free_back_denied").last, view("hands_free_back_denied")),
        )
        fun last(outcome: String) =
            VoiceStrict.Last(outcome = outcome, setting = VoiceStrict.HANDS_FREE, value = VoiceStrict.SAME_AS_BUTTON)
        assertEquals("Approved: \"Same as the talk button\" is on now.", StrictVoice.lastLine(last("setting_changed")))
        assertEquals("You said no, so \"Only trust the talk button\" stays.", StrictVoice.lastLine(last("denied")))
        assertEquals("Nobody answered the card in time, so nothing changed.", StrictVoice.lastLine(last("timed_out")))
        assertEquals("You made it stricter while the card waited, so approving it changed nothing.",
            StrictVoice.lastLine(last("withdrawn")))
        // One wording for both apps: the desktop's voice-training.js has the same title, labels and words.
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var found: java.io.File? = null
        var html: java.io.File? = null
        while (dir != null && found == null) {
            java.io.File(dir, "jarvis-desktop/src/voice-training.js").takeIf { it.isFile }?.let { found = it }
            java.io.File(dir, "jarvis-desktop/src/settings.html").takeIf { it.isFile }?.let { html = it }
            dir = dir.parentFile
        }
        val js = requireNotNull(found).readText().replace("\\\"", "\"").replace("{p}", "Hey Atlas")
        val block = requireNotNull(
            Regex("""HANDS_FREE_TEMPLATES\s*=\s*Object\.freeze\(\[(.*?)\]\);""", RegexOption.DOT_MATCHES_ALL).find(js),
        ) { "HANDS_FREE_TEMPLATES not found in voice-training.js" }.groupValues[1]
        for (c in StrictVoice.HANDS_FREE) {
            assertTrue(c.detail, block.contains(c.detail))
            assertTrue(c.label, block.contains("label: \"${c.label.removeSuffix(" (default)")}\""))
        }
        assertTrue(requireNotNull(html).readText().contains(">Hands-free (\"Hey Atlas\")<"))
    }

    @Test
    fun `the voice check screen shows the hands-free plate only when the PC reports it`() {
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var screen: java.io.File? = null
        while (dir != null && screen == null) {
            screen = java.io.File(dir, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/VoiceCheckScreen.kt")
                .takeIf { it.isFile }
            dir = dir.parentFile
        }
        val src = requireNotNull(screen).readText()
        val at = src.indexOf("if (strict.handsFree.isNotBlank()) {")
        assertTrue(at >= 0)
        val block = src.substring(at, at + 500)
        assertTrue(block, block.contains("title = StrictVoice.HANDS_FREE_TITLE"))
        assertTrue(block, block.contains("setting = VoiceStrict.HANDS_FREE"))
        assertTrue(block, block.contains("choices = StrictVoice.HANDS_FREE"))
    }

    // ------------------- answers about your screen or the camera after "Hey Atlas" --
    //
    // The owner's decision, 2026-09-28: under "Only trust the talk button",
    // an answer about the screen to a "Hey Atlas" question stays on screen,
    // with a sixth setting to allow reading it aloud even then. The fixture
    // carries it (the backend's own statuses and answers).

    /** A real status with `hands_free_screen` set to [value] in the gate and its settings, or taken out (null). */
    private fun withScreen(case: String, value: String?): JsonObject {
        val gate = status(case)["gate"]!!.jsonObject
        val settings = gate["settings"]?.jsonObject.orEmpty() - "hands_free_screen"
        val add: Map<String, JsonPrimitive> =
            if (value == null) emptyMap() else mapOf("hands_free_screen" to JsonPrimitive(value))
        val newGate = gate - "hands_free_screen" - "settings" + add + ("settings" to JsonObject(settings + add))
        return JsonObject(status(case) + ("gate" to JsonObject(newGate)))
    }

    @Test
    fun `screen answers after hey Atlas - read from the PC's real status, and only when the PC reports it`() {
        assertEquals(VoiceStrict.SCREEN_ON_SCREEN, view("trained_three_rounds").handsFreeScreen)
        assertEquals(VoiceStrict.SCREEN_ON_SCREEN, view("hands_free_button_only").handsFreeScreen)
        assertEquals(VoiceStrict.SCREEN_ON_SCREEN, view("screen_aloud_denied").handsFreeScreen)
        assertEquals(VoiceStrict.SCREEN_ALOUD, view("screen_aloud").handsFreeScreen)
        assertEquals(VoiceStrict.SCREEN_ON_SCREEN, view("screen_back_on_screen").handsFreeScreen)
        // An older PC: "" - the screen does not offer it.
        assertEquals("", VoiceStrict.parse(withScreen("trained_three_rounds", null)).handsFreeScreen)
        // A damaged value is the strict one, never "read aloud".
        assertEquals(
            VoiceStrict.SCREEN_ON_SCREEN,
            VoiceStrict.parse(withScreen("trained_three_rounds", "loud")).handsFreeScreen,
        )
        assertTrue(VoiceStrict.read(status("screen_aloud")) is ApiResult.Ok)
    }

    @Test
    fun `screen answers after hey Atlas - keep on screen is at once, read aloud asks and is held on a stale link`() {
        val onScreen = view("hands_free_button_only")
        val aloud = view("screen_aloud")
        assertTrue(StrictVoice.isCurrent(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ON_SCREEN, onScreen))
        assertTrue(StrictVoice.isCurrent(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ALOUD, aloud))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ALOUD))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ON_SCREEN))
        // Keep on screen: never held, even on a stale link.
        assertNull(StrictVoice.blocker(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ON_SCREEN, aloud, "stale"))
        // Read aloud: held on a stale link, sent on a live one.
        assertEquals("stale", StrictVoice.blocker(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ALOUD, onScreen, "stale"))
        assertNull(StrictVoice.blocker(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ALOUD, onScreen, null))
        // An older PC does not offer it.
        assertEquals(
            StrictVoice.NOT_ON_THIS_PC,
            StrictVoice.blocker(
                VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ON_SCREEN, onScreen.copy(handsFreeScreen = ""), null,
            ),
        )
        // A card for it already waiting.
        val waiting = onScreen.copy(pendingKind = "setting", pendingSetting = VoiceStrict.HANDS_FREE_SCREEN,
            pendingValue = VoiceStrict.SCREEN_ALOUD)
        assertEquals(
            "A card for this is already waiting. " + com.jarvis.client.net.Approvals.WHERE,
            StrictVoice.blocker(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ALOUD, waiting, null),
        )
        assertEquals(
            "Waiting for your approval to change this to \"Read aloud\". " + com.jarvis.client.net.Approvals.WHERE,
            StrictVoice.waitingLine(VoiceStrict.HANDS_FREE_SCREEN, waiting),
        )
        // The body is the PC's own mode, with only this setting's two values.
        assertEquals(
            "{\"mode\":\"hands_free_screen\",\"value\":\"screen_aloud\"}",
            VoiceStrict.settingBody(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ALOUD),
        )
        assertEquals(
            "{\"mode\":\"hands_free_screen\",\"value\":\"screen_on_screen\"}",
            VoiceStrict.settingBody(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ON_SCREEN),
        )
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SAME_AS_BUTTON) }.isFailure)
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.HANDS_FREE, VoiceStrict.SCREEN_ALOUD) }.isFailure)
        // The PC's REAL answers: the card, then at once.
        val asked = answer("screen_aloud_waiting")
        assertTrue(asked.accepted && asked.pending)
        assertEquals(202, asked.code)
        val tightened = answer("screen_on_screen")
        assertTrue(tightened.accepted && tightened.changed && !tightened.pending)
        assertEquals("Done - that applies now.", StrictVoice.answerLine(tightened))
    }

    @Test
    fun `screen answers after hey Atlas - the agreed words, the same as the desktop's, and the note`() {
        assertEquals("Answers about your screen or the camera after \"Hey Atlas\"", StrictVoice.HANDS_FREE_SCREEN_TITLE)
        assertEquals(listOf("Keep on screen (recommended)", "Read aloud"), StrictVoice.HANDS_FREE_SCREEN.map { it.label })
        assertEquals(
            listOf(VoiceStrict.SCREEN_ON_SCREEN, VoiceStrict.SCREEN_ALOUD),
            StrictVoice.HANDS_FREE_SCREEN.map { it.value },
        )
        assertEquals(
            "With \"Only trust the talk button\" chosen, a question about your screen or the camera that starts with " +
                "\"Hey Atlas\" gets a written answer only.",
            StrictVoice.HANDS_FREE_SCREEN[0].detail,
        )
        assertEquals(
            "Those answers are read aloud, even with \"Only trust the talk button\" chosen. Anyone near the " +
                "speaker will hear them.",
            StrictVoice.HANDS_FREE_SCREEN[1].detail,
        )
        assertEquals("Keep on screen", StrictVoice.label(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ON_SCREEN))
        assertEquals("Read aloud", StrictVoice.label(VoiceStrict.HANDS_FREE_SCREEN, VoiceStrict.SCREEN_ALOUD))
        // It only matters under "Only trust the talk button": the note says so otherwise, and the choices stay open.
        val same = view("trained_three_rounds")
        assertEquals(StrictVoice.SCREEN_ONLY_WHEN_STRICT, StrictVoice.plateNote(VoiceStrict.HANDS_FREE_SCREEN, same))
        assertTrue(StrictVoice.settingOpen(VoiceStrict.HANDS_FREE_SCREEN, same))
        assertNull(StrictVoice.plateNote(VoiceStrict.HANDS_FREE_SCREEN, view("hands_free_button_only")))
        // The last setting card, from the PC's real status.
        assertEquals(
            "You said no, so \"Keep on screen\" stays.",
            StrictVoice.lastLine(view("screen_aloud_denied").last, view("screen_aloud_denied")),
        )
        assertEquals("Approved: \"Read aloud\" is on now.", StrictVoice.lastLine(view("screen_aloud").last))
        // One wording for both apps: the desktop's voice-training.js has the same labels and words.
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var found: java.io.File? = null
        var html: java.io.File? = null
        while (dir != null && found == null) {
            java.io.File(dir, "jarvis-desktop/src/voice-training.js").takeIf { it.isFile }?.let { found = it }
            java.io.File(dir, "jarvis-desktop/src/settings.html").takeIf { it.isFile }?.let { html = it }
            dir = dir.parentFile
        }
        val js = requireNotNull(found).readText().replace("\\\"", "\"").replace("{p}", "Hey Atlas")
        val block = requireNotNull(
            Regex("""HANDS_FREE_SCREEN_TEMPLATES\s*=\s*Object\.freeze\(\[(.*?)\]\);""", RegexOption.DOT_MATCHES_ALL).find(js),
        ) { "HANDS_FREE_SCREEN_TEMPLATES not found in voice-training.js" }.groupValues[1]
        for (c in StrictVoice.HANDS_FREE_SCREEN) {
            assertTrue(c.detail, block.contains(c.detail))
            assertTrue(c.label, block.contains("label: \"${c.label.removeSuffix(" (recommended)")}\""))
        }
        assertTrue(js.contains(StrictVoice.SCREEN_ONLY_WHEN_STRICT))
        assertTrue(requireNotNull(html).readText().contains(">Answers about your screen or the camera after \"Hey Atlas\"<"))
    }

    @Test
    fun `the voice check screen shows the screen-answers plate only when the PC reports it`() {
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var screen: java.io.File? = null
        while (dir != null && screen == null) {
            screen = java.io.File(dir, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/VoiceCheckScreen.kt")
                .takeIf { it.isFile }
            dir = dir.parentFile
        }
        val src = requireNotNull(screen).readText()
        val at = src.indexOf("if (strict.handsFreeScreen.isNotBlank()) {")
        assertTrue(at >= 0)
        val block = src.substring(at, at + 500)
        assertTrue(block, block.contains("title = StrictVoice.HANDS_FREE_SCREEN_TITLE"))
        assertTrue(block, block.contains("setting = VoiceStrict.HANDS_FREE_SCREEN"))
        assertTrue(block, block.contains("choices = StrictVoice.HANDS_FREE_SCREEN"))
    }

    // ------------------------------------------------------------ Jarvis Live --
    //
    // The owner's answers of 2026-09-28 (docs/LIVE-DESIGN.md): under "Only
    // trust the talk button", Jarvis Live is trusted like the talk button by
    // default however it started; "Only when I start it with the button" and
    // "Be as careful as with Hey Atlas" are stricter and immediate; each
    // looser choice is the voice card. The fixture carries the PC's real
    // statuses and answers.

    @Test
    fun `Jarvis Live - read from the PC's real status, damaged is the strictest`() {
        assertEquals(VoiceStrict.LIVE_TRUST_FULLY, view("live_default").handsFreeLive)
        assertEquals(VoiceStrict.LIVE_BUTTON_START_ONLY, view("live_button_start_only").handsFreeLive)
        assertEquals(VoiceStrict.LIVE_LIKE_WAKE, view("live_caution").handsFreeLive)
        assertEquals(VoiceStrict.LIVE_LIKE_WAKE, view("live_trusted_denied").handsFreeLive)
        assertEquals(VoiceStrict.LIVE_TRUST_FULLY, view("live_trusted").handsFreeLive)
        assertEquals("", VoiceStrict.handsFreeLive(""))
        assertEquals("an unknown value is not offered, as on the desktop", "", VoiceStrict.handsFreeLive("loud"))
    }

    @Test
    fun `Jarvis Live - stricter is at once, looser asks, and only looser is held on a stale link`() {
        val fully = view("live_default")
        val caution = view("live_caution")
        // The PC's REAL answers: stricter at once, looser a card.
        assertTrue(answer("live_button_start_only").changed)
        assertTrue(answer("live_caution").changed)
        val asked = answer("live_trusted_waiting")
        assertTrue(asked.accepted && asked.pending)
        assertEquals(202, asked.code)
        // Which way is looser depends on where it is now.
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_BUTTON_START_ONLY, VoiceStrict.LIVE_TRUST_FULLY))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_BUTTON_START_ONLY, VoiceStrict.LIVE_LIKE_WAKE))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_TRUST_FULLY, VoiceStrict.LIVE_BUTTON_START_ONLY))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_LIKE_WAKE, VoiceStrict.LIVE_TRUST_FULLY))
        assertTrue("unknown now: counted from the strictest",
            VoiceStrict.isLoosening(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_BUTTON_START_ONLY))
        assertNull(StrictVoice.blocker(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_LIKE_WAKE, fully, "stale"))
        assertNull(StrictVoice.blocker(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_BUTTON_START_ONLY, fully, "stale"))
        assertEquals("stale", StrictVoice.blocker(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_TRUST_FULLY, caution, "stale"))
        assertEquals(
            StrictVoice.NOT_ON_THIS_PC,
            StrictVoice.blocker(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_LIKE_WAKE, fully.copy(handsFreeLive = ""), null),
        )
        assertEquals(
            "{\"mode\":\"hands_free_live\",\"value\":\"live_like_hey_jarvis\"}",
            VoiceStrict.settingBody(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.LIVE_LIKE_WAKE),
        )
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.HANDS_FREE_LIVE, VoiceStrict.SCREEN_ALOUD) }.isFailure)
    }

    @Test
    fun `Jarvis Live - the same words as the desktop's, and the plate only when the PC reports it`() {
        assertEquals(
            listOf("Trust Live fully (default)", "Only when I start it with the button", "Be as careful as with \"Hey Atlas\""),
            StrictVoice.HANDS_FREE_LIVE.map { it.label },
        )
        assertEquals(VoiceStrict.LIVE_ORDER, StrictVoice.HANDS_FREE_LIVE.map { it.value })
        assertEquals(StrictVoice.LIVE_ONLY_WHEN_STRICT, StrictVoice.plateNote(
                VoiceStrict.HANDS_FREE_LIVE, view("live_default").copy(handsFree = VoiceStrict.SAME_AS_BUTTON),
            ),
        )
        assertNull(
            StrictVoice.plateNote(
                VoiceStrict.HANDS_FREE_LIVE, view("live_default").copy(handsFree = VoiceStrict.BUTTON_ONLY),
            ))
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var js: java.io.File? = null
        var screen: java.io.File? = null
        while (dir != null && (js == null || screen == null)) {
            java.io.File(dir, "jarvis-desktop/src/voice-training.js").takeIf { it.isFile }?.let { js = it }
            java.io.File(dir, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/VoiceCheckScreen.kt")
                .takeIf { it.isFile }?.let { screen = it }
            dir = dir.parentFile
        }
        val text = requireNotNull(js).readText().replace("\\\"", "\"").replace("{p}", "Hey Atlas")
        val block = requireNotNull(
            Regex("""HANDS_FREE_LIVE_TEMPLATES\s*=\s*Object\.freeze\(\[(.*?)\]\);""", RegexOption.DOT_MATCHES_ALL).find(text),
        ) { "HANDS_FREE_LIVE_TEMPLATES not found in voice-training.js" }.groupValues[1]
        for (c in StrictVoice.HANDS_FREE_LIVE) {
            assertTrue(c.detail, block.contains(c.detail))
            assertTrue(c.label, block.contains("label: \"${c.label.removeSuffix(" (default)")}\""))
        }
        assertTrue(text.contains(StrictVoice.LIVE_ONLY_WHEN_STRICT))
        val src = requireNotNull(screen).readText()
        val at = src.indexOf("if (strict.handsFreeLive.isNotBlank()) {")
        assertTrue(at >= 0)
        assertTrue(src.substring(at, at + 400).contains("choices = StrictVoice.HANDS_FREE_LIVE"))
    }

    // ------------------------------------------ "Better voice" (2026-09-28) --

    /** A real status with one "Better voice" setting set to [value] and its
     *  blocked words to [blocked] (null value: a PC older than it). */
    private fun withBetter(case: String, setting: String, value: String?, blocked: String = ""): JsonObject {
        val gate = status(case)["gate"]!!.jsonObject
        val oldSettings = gate["settings"]?.jsonObject.orEmpty() - setting
        val add: Map<String, JsonPrimitive> =
            if (value == null) emptyMap() else mapOf(setting to JsonPrimitive(value))
        val oldBlocked = oldSettings["blocked"]?.jsonObject.orEmpty()
        val settings = oldSettings - "blocked" + add +
            ("blocked" to JsonObject(oldBlocked + (setting to JsonPrimitive(blocked))))
        val newGate = gate - setting - "settings" + add + ("settings" to JsonObject(settings))
        return JsonObject(status(case) + ("gate" to JsonObject(newGate)))
    }

    @Test
    fun `better voice - read from the PC's real status, strict when damaged, not offered by an older PC`() {
        val v = view("trained_three_rounds")
        assertEquals(VoiceStrict.WAKE_ONE, v.wakeConfirm)
        assertEquals(VoiceStrict.MODEL_TITANET, v.voiceIdModel)
        // The real PC in the fixture has neither extra installed: both are blocked, in its words.
        assertTrue(v.blocked[VoiceStrict.WAKE_CONFIRM].orEmpty().contains("not installed"))
        assertTrue(v.blocked[VoiceStrict.VOICE_ID_MODEL].orEmpty().contains("not installed"))
        assertEquals("", VoiceStrict.parse(withBetter("trained_three_rounds", VoiceStrict.WAKE_CONFIRM, null)).wakeConfirm)
        assertEquals(VoiceStrict.WAKE_BOTH,
            VoiceStrict.parse(withBetter("trained_three_rounds", VoiceStrict.WAKE_CONFIRM, "maybe")).wakeConfirm)
        assertEquals(VoiceStrict.MODEL_TITANET,
            VoiceStrict.parse(withBetter("trained_three_rounds", VoiceStrict.VOICE_ID_MODEL, "other")).voiceIdModel)
        assertTrue(VoiceStrict.read(status("trained_three_rounds")) is ApiResult.Ok)
    }

    @Test
    fun `better voice - two detectors at once, back to one asks, the newer model asks, greyed until installed`() {
        val real = view("trained_three_rounds")
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_ONE))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_BOTH))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.VOICE_ID_MODEL, VoiceStrict.MODEL_RESNET))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.VOICE_ID_MODEL, VoiceStrict.MODEL_TITANET))
        // Not installed on the PC: greyed out, with the PC's own words.
        val why = StrictVoice.blocker(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_BOTH, real, null)
        assertTrue(why.orEmpty(), why.orEmpty().contains("not installed"))
        assertEquals(why, StrictVoice.blockedWhy(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_BOTH, real))
        assertNull(StrictVoice.blockedWhy(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_ONE, real))
        assertTrue(StrictVoice.blocker(VoiceStrict.VOICE_ID_MODEL, VoiceStrict.MODEL_RESNET, real, null)
            .orEmpty().contains("not installed"))
        // Installed: two detectors never held, even on a stale link; back to one is held.
        val ready = VoiceStrict.parse(withBetter("trained_three_rounds", VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_ONE))
        assertNull(StrictVoice.blocker(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_BOTH, ready, "stale"))
        val both = VoiceStrict.parse(withBetter("trained_three_rounds", VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_BOTH))
        assertEquals("stale", StrictVoice.blocker(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_ONE, both, "stale"))
        assertNull(StrictVoice.blocker(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_ONE, both, null))
        val rn = VoiceStrict.parse(withBetter("trained_three_rounds", VoiceStrict.VOICE_ID_MODEL, VoiceStrict.MODEL_TITANET))
        assertEquals("stale", StrictVoice.blocker(VoiceStrict.VOICE_ID_MODEL, VoiceStrict.MODEL_RESNET, rn, "stale"))
        // An older PC does not offer them.
        assertEquals(StrictVoice.NOT_ON_THIS_PC,
            StrictVoice.blocker(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_BOTH, real.copy(wakeConfirm = ""), null))
        // The bodies are the PC's own modes, only with their own values.
        assertEquals("{\"mode\":\"wake_confirm\",\"value\":\"both\"}",
            VoiceStrict.settingBody(VoiceStrict.WAKE_CONFIRM, VoiceStrict.WAKE_BOTH))
        assertEquals("{\"mode\":\"voice_id_model\",\"value\":\"resnet221\"}",
            VoiceStrict.settingBody(VoiceStrict.VOICE_ID_MODEL, VoiceStrict.MODEL_RESNET))
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.VOICE_ID_MODEL, "resnet293") }.isFailure)
        // "Both" chosen but the PC cannot run it: said on the plate.
        assertEquals("Both detectors are chosen.",
            StrictVoice.plateNote(VoiceStrict.WAKE_CONFIRM, both.copy(wakeConfirmNote = "both detectors are chosen")))
        fun last(outcome: String) =
            VoiceStrict.Last(outcome = outcome, setting = VoiceStrict.VOICE_ID_MODEL, value = VoiceStrict.MODEL_RESNET)
        assertEquals("You chose the measured model again while the card waited, so approving it changed nothing.",
            StrictVoice.lastLine(last("withdrawn")))
        assertEquals("You said no, so \"The stronger one (measured)\" stays.", StrictVoice.lastLine(last("denied")))
    }

    @Test
    fun `better voice - the plates use the agreed words, the same as the desktop's, and the screen shows them`() {
        assertEquals("Second \"Hey Atlas\" check", StrictVoice.WAKE_CONFIRM_TITLE)
        assertEquals("Voice-ID model", StrictVoice.VOICE_ID_MODEL_TITLE)
        for (c in StrictVoice.VOICE_ID_MODEL) {
            assertTrue(c.detail, c.detail.contains("cannot tell your voice from a recording or a copy"))
        }
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var found: java.io.File? = null
        var html: java.io.File? = null
        var screen: java.io.File? = null
        while (dir != null && (found == null || screen == null)) {
            java.io.File(dir, "jarvis-desktop/src/voice-training.js").takeIf { it.isFile }?.let { found = it }
            java.io.File(dir, "jarvis-desktop/src/settings.html").takeIf { it.isFile }?.let { html = it }
            java.io.File(dir, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/VoiceCheckScreen.kt")
                .takeIf { it.isFile }?.let { screen = it }
            dir = dir.parentFile
        }
        val js = requireNotNull(found).readText().replace("\\\"", "\"").replace("{p}", "Hey Atlas")
        for ((jsName, list) in listOf("WAKE_CONFIRM_TEMPLATES" to StrictVoice.WAKE_CONFIRM,
                                      "VOICE_ID_MODEL" to StrictVoice.VOICE_ID_MODEL)) {
            val block = requireNotNull(
                Regex("""$jsName\s*=\s*Object\.freeze\(\[(.*?)\]\);""", RegexOption.DOT_MATCHES_ALL).find(js),
            ) { "$jsName not found in voice-training.js" }.groupValues[1]
            for (c in list) {
                assertTrue(c.detail, block.contains(c.detail))
                assertTrue(c.label, block.contains("label: \"${c.label.removeSuffix(" (default)").removeSuffix(" (recommended)")}\""))
            }
        }
        val page = requireNotNull(html).readText()
        assertTrue(page.contains(">Second \"Hey Atlas\" check<") && page.contains(">Voice-ID model<"))
        val src = requireNotNull(screen).readText()
        for ((guard, name) in listOf("strict.wakeConfirm" to "WAKE_CONFIRM", "strict.voiceIdModel" to "VOICE_ID_MODEL")) {
            val at = src.indexOf("if ($guard.isNotBlank()) {")
            assertTrue(guard, at >= 0)
            val block = src.substring(at, at + 400)
            assertTrue(block, block.contains("setting = VoiceStrict.$name") && block.contains("choices = StrictVoice.$name"))
        }
    }

    /** A real status with `wake.sensitivity` at [value] (null: a PC older than it). */
    private fun withSensitivity(case: String, value: String?): JsonObject {
        val wake = status(case)["wake"]?.jsonObject.orEmpty() - "sensitivity"
        val add: Map<String, JsonPrimitive> =
            if (value == null) emptyMap() else mapOf("sensitivity" to JsonPrimitive(value))
        return JsonObject(status(case) + ("wake" to JsonObject(wake + add)))
    }

    @Test
    fun `wake sensitivity - read from the PC's real status, only more sensitive asks, held on a stale link`() {
        val real = view("trained_three_rounds")
        assertEquals(VoiceStrict.SENS_NORMAL, real.wakeSensitivity)
        // A bar set by hand ("custom") and an older PC: not offered.
        assertEquals("", VoiceStrict.parse(withSensitivity("trained_three_rounds", "custom")).wakeSensitivity)
        assertEquals("", VoiceStrict.parse(withSensitivity("trained_three_rounds", null)).wakeSensitivity)
        assertEquals(StrictVoice.NOT_ON_THIS_PC,
            StrictVoice.blocker(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_FEWER, real.copy(wakeSensitivity = ""), null))
        assertTrue(VoiceStrict.isLoosening(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_MORE))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_NORMAL))
        assertFalse(VoiceStrict.isLoosening(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_FEWER))
        assertNull(StrictVoice.blocker(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_FEWER, real, "stale"))
        assertEquals("stale", StrictVoice.blocker(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_MORE, real, "stale"))
        assertNull(StrictVoice.blocker(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_MORE, real, null))
        assertEquals("{\"mode\":\"wake_sensitivity\",\"value\":\"more_sensitive\"}",
            VoiceStrict.settingBody(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_MORE))
        assertTrue(runCatching { VoiceStrict.settingBody(VoiceStrict.WAKE_SENSITIVITY, "custom") }.isFailure)
        assertEquals("More sensitive", StrictVoice.label(VoiceStrict.WAKE_SENSITIVITY, VoiceStrict.SENS_MORE))
    }

    @Test
    fun `wake sensitivity - the same words as the desktop's, and the screen shows the plate`() {
        assertEquals("How easily \"Hey Atlas\" wakes", StrictVoice.WAKE_SENSITIVITY_TITLE)
        var dir: java.io.File? = java.io.File(System.getProperty("user.dir") ?: ".").absoluteFile
        var js: java.io.File? = null
        var screen: java.io.File? = null
        while (dir != null && (js == null || screen == null)) {
            java.io.File(dir, "jarvis-desktop/src/voice-training.js").takeIf { it.isFile }?.let { js = it }
            java.io.File(dir, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/VoiceCheckScreen.kt")
                .takeIf { it.isFile }?.let { screen = it }
            dir = dir.parentFile
        }
        val text = requireNotNull(js).readText().replace("\\\"", "\"").replace("{p}", "Hey Atlas")
        val block = requireNotNull(
            Regex("""WAKE_SENSITIVITY_TEMPLATES\s*=\s*Object\.freeze\(\[(.*?)\]\);""", RegexOption.DOT_MATCHES_ALL).find(text),
        ) { "WAKE_SENSITIVITY_TEMPLATES not found in voice-training.js" }.groupValues[1]
        for (c in StrictVoice.WAKE_SENSITIVITY) {
            assertTrue(c.detail, block.contains(c.detail))
            assertTrue(c.label, block.contains("label: \"${c.label.removeSuffix(" (default)")}\""))
        }
        val src = requireNotNull(screen).readText()
        val at = src.indexOf("if (strict.wakeSensitivity.isNotBlank()) {")
        assertTrue(at >= 0)
        val plate = src.substring(at, at + 400)
        assertTrue(plate, plate.contains("setting = VoiceStrict.WAKE_SENSITIVITY") &&
            plate.contains("choices = StrictVoice.WAKE_SENSITIVITY"))
    }
}
