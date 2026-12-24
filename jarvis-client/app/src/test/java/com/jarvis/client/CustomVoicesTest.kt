package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.CustomVoices
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayOutputStream

/**
 * Custom voices on the phone, against what the PC REALLY answers:
 * `contract/phone-voice-cases.json` (`voices`), written by
 * tools/gen_phone_voice_cases.py from backend/jarvis_voices.py's own
 * status(), create(), switch(), delete() and set_better().
 */
class CustomVoicesTest {

    private val voices: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/phone-voice-cases.json")) {
            "contract/phone-voice-cases.json is missing - run tools/gen_phone_voice_cases.py"
        }.readText()
        (JarvisJson.parseToJsonElement(text) as JsonObject)["voices"]!!.jsonObject
    }

    private fun raw(case: String) = voices["status"]!!.jsonObject[case]!!.jsonObject

    private fun status(case: String) = requireNotNull(CustomVoices.parse(raw(case))) { "$case did not parse" }

    private fun answer(case: String): CustomVoices.Answer {
        val a = voices["answers"]!!.jsonObject[case]!!.jsonObject
        return CustomVoices.answer(a["status"]!!.jsonPrimitive.int, a["body"]!!.jsonObject)
    }

    private val stale = "Not connected to the desktop, so this cannot be delivered."

    // ------------------------------------------------------------ reading --

    @Test
    fun `every real status reads`() {
        for (case in voices["status"]!!.jsonObject.keys) {
            val s = status(case)
            assertTrue(case, s.voices.first().builtin)
            assertEquals(case, CustomVoices.BUILTIN, s.voices.first().id)
            assertEquals(case, 5, s.sentences.size)
        }
    }

    @Test
    fun `the list, the one in use, the engine and the limits`() {
        val s = status("speaking_custom")
        assertEquals("grandpa", s.active)
        assertEquals("Grandpa", s.activeName)
        assertEquals("zipvoice", s.speakingWith)
        assertEquals(listOf("grandpa"), s.custom.map { it.id })
        assertEquals(5.3, s.custom[0].seconds, 0.0)
        assertEquals("Jarvis speaks in \"Grandpa\", made by ZipVoice, on your PC's processor.", CustomVoices.nowLine(s))
        assertNull(CustomVoices.fallbackLine(s))
        assertEquals(3.0, s.limits.minSeconds, 0.0)
        assertEquals(40, s.limits.maxNameChars)
        assertEquals("Jarvis speaks in its built-in voice.", CustomVoices.nowLine(status("empty")))
    }

    @Test
    fun `when the chosen voice cannot be made, the reason is shown`() {
        val s = status("fallback")
        assertEquals("kokoro", s.speakingWith)
        assertEquals(
            "Atlas is using its built-in voice instead, because ZipVoice could not be loaded (RuntimeError).",
            CustomVoices.fallbackLine(s),
        )
        assertEquals(
            listOf("Built-in voice: 28 characters, ready in 0.5 s for 1.0 s of speech - built-in voice " +
                "used because ZipVoice could not be loaded (RuntimeError)."),
            CustomVoices.timingLines(s),
        )
    }

    @Test
    fun `recent timings, newest first, never any text`() {
        val lines = CustomVoices.timingLines(status("speaking_custom"))
        assertEquals(listOf("ZipVoice: 54 characters, ready in 0.5 s for 3.6 s of speech."), lines)
        assertTrue(CustomVoices.timingLines(status("empty")).isEmpty())
    }

    @Test
    fun `a broken folder is listed with its reason`() {
        val broken = status("broken_folder").voices.first { it.id == "broken" }
        assertFalse(broken.ready)
        assertTrue(broken.why, broken.why.contains("its recording or its words are missing"))
    }

    @Test
    fun `a waiting card and the last card's outcome`() {
        assertEquals(
            "Waiting for your approval to add \"Aunt May\". Approve it on your PC or on this phone's Home screen.",
            CustomVoices.pendingLine(status("create_waiting")),
        )
        assertNull(CustomVoices.pendingLine(status("empty")))
        assertEquals("The voice \"Grandpa\" was added. Switch to it to hear it.", CustomVoices.lastLine(status("one_voice")))
    }

    @Test
    fun `an older PC, or none installed, is said plainly`() {
        assertTrue(CustomVoices.read(ApiResult.Failed(ApiError.NotFound)) is CustomVoices.Read.Missing)
        assertTrue(CustomVoices.read(ApiResult.Failed(ApiError.NotAvailable)) is CustomVoices.Read.Missing)
        assertTrue(CustomVoices.read(ApiResult.Ok(raw("empty"))) is CustomVoices.Read.Loaded)
        assertNull(CustomVoices.parse(JsonObject(mapOf("available" to JsonPrimitive(false)))))
    }

    // ------------------------------------------------------------ answers --

    @Test
    fun `adding asks - a 202 and the PC's own words`() {
        val a = answer("create")
        assertEquals(202, a.code)
        assertTrue(a.pending)
        assertTrue(a.accepted)
        assertEquals("Approve the card on your PC or phone to add the voice. Nothing is kept until you do.",
            CustomVoices.answerLine(a))
    }

    @Test
    fun `a 202 is a card up, whatever else the body says`() {
        // The real 202, with its `pending` field taken out: the status code alone says a card is up.
        val a = voices["answers"]!!.jsonObject["create"]!!.jsonObject
        val body = JsonObject(a["body"]!!.jsonObject - "pending")
        assertTrue(CustomVoices.answer(202, body).pending)
        assertFalse(CustomVoices.answer(200, body).pending)
    }

    @Test
    fun `the owner's own voice is refused, with the owner's wording first`() {
        val a = answer("create_owner_voice")
        assertEquals(409, a.code)
        assertEquals("owner_voice", a.refused)
        assertFalse(a.accepted)
        val line = CustomVoices.answerLine(a)
        assertTrue(line, line.startsWith("This sounds like you, so Atlas won't copy it. This recording sounds too much like YOUR voice"))
    }

    @Test
    fun `when the PC could not check whose voice it is, it says so first`() {
        // Hand-built: the fixture has no such case. The shape is
        // backend/jarvis_voices.py's own refusal ("refused" plus the PC's
        // sentence), carried in `error` like the owner_voice one above.
        for (why in listOf("owner_check_failed", "no_voice_check")) {
            val a = CustomVoices.Answer(
                code = 409, ok = false, pending = false,
                error = "the recording could not be compared with your voice print (too quiet or too short), so it was refused",
                message = "", refused = why, active = "",
            )
            assertEquals(
                why,
                "Atlas could not make sure this is not your own voice, so it won't copy it. " +
                    "The recording could not be compared with your voice print (too quiet or too short), so it was refused.",
                CustomVoices.answerLine(a),
            )
            assertEquals(
                why,
                CustomVoices.OWNER_CHECK_FAILED,
                CustomVoices.answerLine(a.copy(error = "")),
            )
        }
    }

    @Test
    fun `the add form and the timings use the desktop's words`() {
        assertEquals(
            "Only add the voice of someone who has agreed to it. A recording that sounds like you is refused. " +
                "The recording stays on your PC; nothing is sent anywhere else.",
            CustomVoices.CONSENT,
        )
        assertEquals("How long speaking took", CustomVoices.TIMINGS_TITLE)
    }

    @Test
    fun `refusals are the PC's sentences`() {
        assertEquals("There is already a voice called \"Grandpa\".", CustomVoices.answerLine(answer("create_name_taken")))
        assertTrue(CustomVoices.answerLine(answer("create_words_do_not_fit")).startsWith("The words do not fit the recording"))
        assertTrue(CustomVoices.answerLine(answer("create_too_short")).startsWith("The recording has 1.8 seconds of speech"))
        assertEquals("A voice card is already waiting - approve or deny it first.",
            CustomVoices.answerLine(answer("create_card_waiting")))
        assertEquals("There is no voice with that id.", CustomVoices.answerLine(answer("active_unknown")))
        assertEquals("The built-in voice cannot be deleted.", CustomVoices.answerLine(answer("delete_builtin")))
        assertTrue(CustomVoices.answerLine(answer("better_no_card")).startsWith("The better voice cannot be turned on"))
    }

    @Test
    fun `switching to a custom voice asks, back to built-in is at once`() {
        val custom = answer("active_custom")
        assertEquals(202, custom.code)
        assertTrue(custom.pending)
        val builtin = answer("active_builtin")
        assertEquals(200, builtin.code)
        assertFalse(builtin.pending)
        assertEquals("builtin", builtin.active)
        assertEquals("Jarvis speaks in its built-in voice.", CustomVoices.answerLine(builtin))
        assertFalse(answer("active_already").pending)
    }

    @Test
    fun `deleting is at once and says which voice is in use after`() {
        val d = answer("delete")
        assertEquals(200, d.code)
        assertTrue(d.accepted)
        assertEquals("builtin", d.active)
    }

    @Test
    fun `the better voice - on asks, off is at once`() {
        assertTrue(answer("better_on").pending)
        assertEquals(202, answer("better_on").code)
        assertFalse(answer("better_off").pending)
        assertEquals("The better voice is off.", CustomVoices.answerLine(answer("better_off")))
        assertTrue(CustomVoices.answerLine(answer("better_waiting")).contains("already waiting"))
        val can = status("better_can_turn_on").better
        assertTrue(can.canTurnOn)
        assertFalse(status("empty").better.canTurnOn)
        assertEquals("Waiting for your approval to turn it on. Approve it on your PC or on this phone's Home screen.",
            CustomVoices.betterLine(status("better_waiting")))
        assertTrue(CustomVoices.betterLine(status("empty")).startsWith("Needs a capable second graphics card"))
    }

    // ---------------------------------------------------------------- rules --

    @Test
    fun `only the requests that raise a card are held on a stale link`() {
        val s = status("one_voice")
        assertEquals(stale, CustomVoices.blocker(raisesCard = true, linkBlocker = stale, status = s))
        assertNull(CustomVoices.blocker(raisesCard = false, linkBlocker = stale, status = s))
        assertNull(CustomVoices.blocker(raisesCard = true, linkBlocker = null, status = s))
        assertNotNull(CustomVoices.blocker(raisesCard = true, linkBlocker = null, status = status("create_waiting")))
    }

    @Test
    fun `add is checked on the phone first`() {
        val s = status("one_voice")
        val wav = wav(16_000, 1, 16, 5.0)
        assertEquals(stale, CustomVoices.createBlocker("Aunt May", "Hello", wav, 5.0, s, stale))
        assertEquals("Give the voice a name.", CustomVoices.createBlocker(" ", "Hello", wav, 5.0, s, null))
        assertEquals("There is already a voice called \"grandpa\".",
            CustomVoices.createBlocker("grandpa", "Hello", wav, 5.0, s, null))
        assertEquals("Record the sentence, or pick an audio file.", CustomVoices.createBlocker("Aunt May", "Hello", null, null, s, null))
        assertEquals("Type exactly what is said in the recording.", CustomVoices.createBlocker("Aunt May", "  ", wav, 5.0, s, null))
        assertTrue(CustomVoices.createBlocker("Aunt May", "Hello", wav, 2.0, s, null)!!.contains("at least 3 seconds"))
        assertNull(CustomVoices.createBlocker("Aunt May", "Hello there", wav, 5.0, s, null))
        assertNotNull(CustomVoices.createBlocker("Aunt May", "Hello there", wav, 5.0, status("create_waiting"), null))
    }

    @Test
    fun `the create body carries the shown words exactly, escaped`() {
        val body = CustomVoices.createBody(" Aunt \"May\" ", byteArrayOf(1, 2, 3), "Hello, \"there\".")
        val o = JarvisJson.parseToJsonElement(body).jsonObject
        assertEquals("Aunt \"May\"", o["name"]!!.jsonPrimitive.content)
        assertEquals("Hello, \"there\".", o["transcript"]!!.jsonPrimitive.content)
        assertEquals("AQID", o["clip"]!!.jsonPrimitive.content)
        assertEquals("{\"voice\":\"builtin\"}", CustomVoices.activeBody("builtin"))
        assertEquals("{\"enabled\":false}", CustomVoices.betterBody(false))
    }

    // ------------------------------------------------------------ WAV files --

    @Test
    fun `a picked file is checked the way the PC reads it`() {
        assertEquals(CustomVoices.WavCheck.Ok(5.0), CustomVoices.checkWav(wav(24_000, 1, 16, 5.0)))
        assertEquals(CustomVoices.WavCheck.Ok(4.0), CustomVoices.checkWav(wav(48_000, 2, 24, 4.0)))
        assertTrue(CustomVoices.checkWav(wav(16_000, 1, 8, 2.0)) is CustomVoices.WavCheck.Bad)
        assertTrue(CustomVoices.checkWav(wav(96_000, 1, 16, 1.0)) is CustomVoices.WavCheck.Bad)
        assertTrue(CustomVoices.checkWav(wav(16_000, 1, 16, 1.0, format = 3)) is CustomVoices.WavCheck.Bad)
        assertEquals(
            CustomVoices.WavCheck.Bad("That file is not a WAV recording. Pick a .wav file."),
            CustomVoices.checkWav("ID3 not a wav at all".toByteArray()),
        )
        assertTrue(CustomVoices.checkWav(ByteArray(3_000_000)) is CustomVoices.WavCheck.Bad)
    }

    @Test
    fun `each engine in a line, with the PC's reason when it cannot speak`() {
        assertEquals(
            listOf(
                "Built-in voice (Kokoro): ready.",
                "ZipVoice, on your PC's processor: ZipVoice could not be loaded (RuntimeError).",
                "Better voice (F5-TTS), on the second graphics card: Not running - it starts when " +
                    "Jarvis speaks in a custom voice.",
            ),
            CustomVoices.engineLines(status("fallback")),
        )
    }

    @Test
    fun `a picked file is kept only when it can be used, and a recording must be long enough`() {
        val ok = CustomVoices.picked(wav(24_000, 1, 16, 5.0))
        assertNull(ok.problem)
        assertEquals(5.0, ok.seconds!!, 0.0)
        val bad = CustomVoices.picked("not a wav".toByteArray())
        assertEquals(0, bad.bytes.size)
        assertNotNull(bad.problem)
        assertEquals("That was too short: read the whole sentence, at least 3 seconds.",
            CustomVoices.recordingProblem(2.0f))
        assertNull(CustomVoices.recordingProblem(4.5f))
        assertNotNull(CustomVoices.recordingProblem(12.5f))
    }

    @Test
    fun `how fast Jarvis speaks - the PC's choices and words, no card`() {
        val sp = requireNotNull(status("empty").speed) { "no speed block" }
        assertEquals(listOf("slower", "normal", "faster"), sp.choices.map { it.id })
        assertEquals(listOf("Slower", "Normal", "Faster"), sp.choices.map { it.label })
        assertEquals("normal", sp.choice)
        assertEquals(CustomVoices.SPEED_TITLE, sp.title)
        assertTrue(sp.detail, sp.detail.contains("never asks first"))
        assertEquals("", sp.note)
        assertEquals("faster", status("speed_faster").speed?.choice)
        assertEquals("{\"speed\":\"faster\"}", CustomVoices.speedBody("faster"))
        val a = answer("speed_faster")
        assertTrue(a.accepted)
        assertFalse("no card for the speed", a.pending)
        assertEquals("Atlas now speaks faster.", CustomVoices.answerLine(a))
        assertEquals("The speed must be slower, normal or faster.", CustomVoices.answerLine(answer("speed_bad")))
        // A PC too old to have it sends no `speed`: nothing is shown.
        assertNull(CustomVoices.parse(JsonObject(raw("empty") - "speed"))?.speed)
    }

    @Test
    fun `Jarvis's built-in voice - the PC's choices and words, no card`() {
        val sk = requireNotNull(status("empty").speaker) { "no speaker block" }
        // By NAME since 2026-09-29 (Kokoro v1.0); no pack installed = the old list.
        assertEquals(
            listOf("af", "af_bella", "af_nicole", "af_sarah", "am_michael", "bf_emma", "bf_isabella", "bm_george", "bm_lewis"),
            sk.choices.map { it.id },
        )
        assertEquals("American (female) - Default", sk.choices[0].label)
        assertEquals("British (male) - George", sk.choices[7].label)
        assertEquals("af", sk.choice)
        assertEquals(CustomVoices.SPEAKER_TITLE, sk.title)
        assertEquals("", sk.note)
        assertEquals("bm_george", status("speaker_george").speaker?.choice)
        assertEquals("{\"speaker\":\"bm_george\"}", CustomVoices.speakerBody("bm_george"))
        val a = answer("speaker_george")
        assertTrue(a.accepted)
        assertFalse("no card for the built-in voice choice", a.pending)
        assertEquals("Jarvis's built-in voice is now British (male) - George.", CustomVoices.answerLine(a))
        assertEquals("Choose one of the listed voices.", CustomVoices.answerLine(answer("speaker_bad")))
        // A PC too old to have it sends no `speaker`: nothing is shown.
        assertNull(CustomVoices.parse(JsonObject(raw("empty") - "speaker"))?.speaker)
    }

    @Test
    fun `the picker marks the voice the owner saved, not only the one that speaks`() {
        // The owner's report, 2026-11-02: he saved a voice, it was not the one
        // that spoke, and the picker marked the pack default as his choice.
        // The PC now answers `choice` (the voice that SPEAKS) plus `saved`
        // (the one he chose); this is a real response with only `saved` moved
        // to a different row, so both are voices the picker really draws.
        val speaker = raw("pack_v1_chosen")["speaker"]!!.jsonObject.toMutableMap().apply {
            put("saved", JsonPrimitive("bm_george"))
        }
        val fallback = raw("pack_v1_chosen").toMutableMap().apply { put("speaker", JsonObject(speaker)) }
        val sk = requireNotNull(CustomVoices.parse(JsonObject(fallback))?.speaker) { "no speaker block" }

        // The voice that SPEAKS keeps its old meaning: the screens that name
        // the sound (VoiceNow's "Voice: ..., from your PC") still read the truth.
        assertEquals("af_heart", sk.choice)
        // The voice the owner CHOSE is read from the new field, and it is the
        // one the picker marks - a row that really is on the screen.
        assertEquals("bm_george", sk.saved)
        assertEquals("bm_george", sk.chosen)
        assertNotEquals(sk.choice, sk.chosen)
        assertTrue(
            "the marked voice must be one of the rows the picker draws",
            sk.choices.any { it.id == sk.chosen },
        )

        // A PC older than `speaker.saved` sends no field at all: nothing is
        // invented, and the picker marks the speaking voice as it always did.
        val older = requireNotNull(CustomVoices.parse(raw("pack_v1_chosen"))?.speaker)
        assertEquals("af_heart", older.saved)
        assertEquals(older.choice, older.chosen)

        // `saved: null` - the owner never chose one - reads as "" too, so the
        // default is marked because it really is what he is getting.
        val never = requireNotNull(status("empty").speaker)
        assertEquals("", never.saved)
        assertEquals(never.choice, never.chosen)
    }

    @Test
    fun `Voice follows the face - an on-off switch, the PC's words and line, no card`() {
        // OFF by default (the owner's 2026-09-28 decision), and it says so -
        // with no face saved, and with one showing: a face alone never turns it on.
        for (case in listOf("empty", "face_default_off")) {
            val none = requireNotNull(status(case).faceVoice) { "$case: no face_voice block" }
            assertFalse("$case: off by default", none.enabled)
            assertFalse(case, none.speaking)
            assertEquals(CustomVoices.FACE_TITLE, none.title)
            assertEquals(case, "Off: the built-in voice stays the same whatever the face.", none.line)
        }
        // The red panda showing: its own voice speaks, and the built-in
        // voice choice says so.
        val panda = requireNotNull(status("face_showing").faceVoice)
        assertTrue(panda.speaking)
        assertEquals("Speaking as the Red Panda: Bella, a little higher.", panda.line)
        assertTrue(status("face_showing").speaker!!.note.contains("Red Panda face is showing"))
        val off = requireNotNull(status("face_off").faceVoice)
        assertFalse(off.enabled)
        assertEquals("Off: the built-in voice stays the same whatever the face.", off.line)
        assertEquals("{\"enabled\":true}", CustomVoices.faceBody(true))
        assertEquals("{\"enabled\":false}", CustomVoices.faceBody(false))
        val a = answer("face_off")
        assertTrue(a.accepted)
        assertFalse("no card for the face's voice", a.pending)
        assertEquals("Jarvis's voice now stays the same whatever the face.", CustomVoices.answerLine(a))
        val b = answer("face_on")
        assertTrue(b.accepted)
        assertFalse("no card for the face's voice", b.pending)
        assertEquals("Jarvis's voice now follows the face.", CustomVoices.answerLine(b))
        assertEquals("Choose on or off.", CustomVoices.answerLine(answer("face_bad")))
        // A PC too old to have it sends no `face_voice`: nothing is shown.
        assertNull(CustomVoices.parse(JsonObject(raw("empty") - "face_voice"))?.faceVoice)
    }

    @Test
    fun `each animal keeps its own answer - the PC's lines, shown as sent`() {
        // The owner's scenario (2026-09-28): the panda "Keep my voice", then
        // the owl "Use it" - the switch is on and the owl speaks as the owl.
        val owl = requireNotNull(status("face_offer_used").faceVoice)
        assertTrue(owl.enabled)
        assertTrue(owl.speaking)
        assertEquals("Speaking as the Pygmy Owl: Nicole, a little higher.", owl.line)
        assertNull(owl.offer)
        // The panda showing again: the switch is on, but it keeps the normal voice.
        val panda = requireNotNull(status("face_kept_on").faceVoice)
        assertTrue(panda.enabled)
        assertFalse("a kept animal never speaks as itself", panda.speaking)
        assertEquals("You chose to keep your voice for the Red Panda.", panda.line)
        assertNull("the panda was answered for: no question", panda.offer)
        // The monkey, never answered for: asked with the switch on, and silent as itself.
        val monkey = requireNotNull(status("face_unanswered_on").faceVoice)
        assertTrue(monkey.enabled)
        assertFalse(monkey.speaking)
        assertEquals("The Monkey will ask once whether to use its own voice.", monkey.line)
        val offer = requireNotNull(monkey.offer) { "the monkey was not asked" }
        assertEquals("monkey", offer.face)
        assertEquals("The Monkey has its own voice. Use it?", offer.question)
    }

    @Test
    fun `each animal's voice - the PC's rows, choices and words, no card`() {
        for (case in voices["status"]!!.jsonObject.keys) {
            val fv = requireNotNull(status(case).faceVoice) { "$case: no face_voice" }
            assertEquals(case, listOf("redpanda", "pygmyowl", "seaotter", "monkey", "robot", "cat", "penguin", "axolotl", "dragon",
                "steward", "archivist", "navigator", "oracle", "prism", "knight", "breakwater", "keystone", "diver", "whiz", "moonherald", "rainmaker", "headliner", "olympian", "vanguard", "made"), fv.animals.map { it.face })
            assertTrue("$case: ${fv.choices.voices.size} voices", fv.choices.voices.size >= 9)
            assertTrue(case, fv.choices.voices.none { it.id == "af_sky" || it.id == "am_adam" })
            assertEquals(case, listOf("slower", "normal", "faster"), fv.choices.paces.map { it.id })
            assertEquals(case, -3.0, fv.choices.pitchMin, 0.0)
            assertEquals(case, 4.0, fv.choices.pitchMax, 0.0)
            assertEquals(case, 0.5, fv.choices.pitchStep, 0.0)
            assertEquals(case, CustomVoices.ANIMALS_TITLE, fv.animalsTitle)
        }
        val own = requireNotNull(status("face_showing").faceVoice).animals
        assertEquals(
            listOf(
                Triple("af_bella", 2.0, "normal"),
                Triple("af_nicole", 1.0, "slower"),
                Triple("af_sarah", 3.0, "faster"),
                Triple("am_michael", 1.0, "normal"),
                Triple("bf_emma", 2.0, "faster"),
                Triple("bf_isabella", 1.0, "normal"),
                Triple("bm_lewis", 3.0, "faster"),
                Triple("af", 3.0, "normal"),
                Triple("bm_george", 2.0, "normal"),
                Triple("bm_george", -1.0, "normal"),
                Triple("bf_emma", -1.0, "slower"),
                Triple("am_michael", -1.0, "normal"),
                Triple("bm_lewis", -3.0, "slower"),
                Triple("af_nicole", 2.5, "normal"),
                Triple("bm_george", -2.5, "normal"),
                Triple("am_michael", -2.5, "slower"),
                Triple("bm_lewis", -1.5, "normal"),
                Triple("am_michael", -2.0, "normal"),
                Triple("am_michael", 2.5, "faster"),
                Triple("bf_isabella", -1.0, "slower"),
                Triple("bf_emma", 3.5, "normal"),
                Triple("af_sarah", -1.0, "faster"),
                Triple("bm_george", -1.5, "slower"),
                Triple("af_nicole", -1.0, "normal"),
                Triple("af", 0.0, "normal"),
            ),
            own.map { Triple(it.speaker, it.semitones, it.pace) },
        )
        assertFalse(own.any { it.changed })
        assertEquals("Bella, 2 steps higher, at normal pace.", own[0].line)
        val panda = requireNotNull(status("animal_changed").faceVoice).animals[0]
        assertEquals("af_sarah", panda.speaker)
        assertEquals(-1.5, panda.semitones, 0.0)
        assertEquals("faster", panda.pace)
        assertTrue(panda.changed)
        assertEquals("Sarah, 1.5 steps deeper, a little faster.", panda.line)
        assertEquals(
            "Speaking as the Red Panda: Sarah, a little deeper.",
            requireNotNull(status("animal_changed").faceVoice).line,
        )
        val set = answer("animal_set")
        assertTrue(set.accepted)
        assertFalse("no card for an animal's voice", set.pending)
        assertEquals(
            "The Red Panda's voice is now Sarah, 1.5 steps deeper, a little faster.",
            CustomVoices.answerLine(set),
        )
        assertEquals("The Red Panda speaks in its own voice again.", CustomVoices.answerLine(answer("animal_reset")))
        assertEquals(
            "The pitch must be from 3 steps deeper to 4 steps higher, in half steps.",
            CustomVoices.answerLine(answer("animal_bad")),
        )
        assertEquals(
            "Choose one of the animals or the Robot.",
            CustomVoices.answerLine(answer("animal_try_bad")),
        )
        // A PC too old to have the rows: the switch alone, no rows.
        val old = JsonObject(raw("empty") + ("face_voice" to JsonObject(mapOf("enabled" to JsonPrimitive(true)))))
        assertTrue(requireNotNull(CustomVoices.parse(old)?.faceVoice).animals.isEmpty())
    }

    @Test
    fun `each animal's voice - what is sent, and the pitch in words`() {
        assertEquals(
            "{\"face\":\"redpanda\",\"speaker\":\"af_sarah\",\"semitones\":-1.5,\"pace\":\"faster\"}",
            CustomVoices.animalBody("redpanda", "af_sarah", -1.5, "faster"),
        )
        assertEquals("2.0", CustomVoices.halfSteps(2.0))
        assertEquals("0.5", CustomVoices.halfSteps(0.4999))
        assertEquals("0.0", CustomVoices.halfSteps(Double.NaN))
        assertEquals("{\"face\":\"seaotter\",\"reset\":true}", CustomVoices.animalResetBody("seaotter"))
        assertEquals("{\"face\":\"pygmyowl\"}", CustomVoices.animalTryBody("pygmyowl"))
        val c = CustomVoices.AnimalChoices()
        assertEquals(2.5, CustomVoices.nextPitch(2.0, up = true, c)!!, 0.0)
        assertEquals(-3.0, CustomVoices.nextPitch(-2.5, up = false, c)!!, 0.0)
        assertNull("no deeper than 3 steps", CustomVoices.nextPitch(-3.0, up = false, c))
        assertNull("no higher than 4 steps", CustomVoices.nextPitch(4.0, up = true, c))
        assertEquals(
            listOf("2 steps higher", "1.5 steps deeper", "Normal pitch", "1 step higher", "0.5 steps higher"),
            listOf(2.0, -1.5, 0.0, 1.0, 0.5).map { CustomVoices.pitchWords(it) },
        )
        assertEquals(listOf("+2", "-1.5", "0"), listOf(2.0, -1.5, -0.0).map { CustomVoices.pitchShort(it) })
    }

    @Test
    fun `Try it - the desktop's words, and one at a time on the PC`() {
        // The same sentences as custom-voices.js (the desktop's
        // tests/custom-voices.mjs reads this file and holds the two together).
        assertEquals("Asking the PC for the sound…", CustomVoices.TRY_ASKING)
        assertEquals("Playing the Red Panda's voice.", CustomVoices.tryPlaying("Red Panda"))
        assertEquals("That was the Red Panda's voice.", CustomVoices.tryDone("Red Panda"))
        assertEquals("Atlas is busy talking or listening. Try it again in a moment.", CustomVoices.TRY_BUSY)
        assertEquals("Stopped, because Atlas is talking or listening now.", CustomVoices.TRY_STOPPED)
        assertEquals(
            "Your PC cannot play an animal's voice yet. In PowerShell on the PC, in the Jarvis folder, run: .\\scripts\\apply-patches.ps1 . Then restart Jarvis.",
            CustomVoices.TRY_UPDATE,
        )
        // A second Try it while the PC is still making one: its own words.
        val busy = answer("animal_try_busy")
        assertEquals(429, busy.code)
        assertEquals(
            "The PC is still making another voice sample. Try again in a moment.",
            CustomVoices.sentence(busy.error),
        )
    }

    @Test
    fun `the voice pack - by name, two packs, and the choice that carried over`() {
        // The old pack offers nine and says where the new one is; Kokoro v1.0
        // offers eleven, Heart first (the best rated), and says how to make
        // Ashby and Clara (they are not made yet).
        val old = requireNotNull(status("pack_old").speaker)
        assertEquals(9, old.choices.size)
        assertTrue(old.note, old.note.startsWith("Better voices are available: Kokoro v1.0 "))
        val v1 = requireNotNull(status("pack_v1").speaker)
        assertEquals(
            listOf(
                "af_heart", "af_bella", "af_nicole", "af_sarah", "am_michael", "am_fenrir", "am_puck",
                "bf_emma", "bf_isabella", "bm_george", "bm_lewis",
            ),
            v1.choices.map { it.id },
        )
        assertEquals("af_heart", v1.choice)
        assertTrue(v1.note, v1.note.startsWith("Ashby and Clara, two voices made for Jarvis, are not made yet. To make them, run the one line "))
        assertTrue("no plain line on a voice that is not one of the two", v1.choices.all { it.detail.isEmpty() })
        assertEquals("American (female) - Heart", v1.choices[0].label)
        assertEquals("af_heart", status("pack_v1_chosen").speaker?.choice)
        assertEquals(
            "Jarvis's built-in voice is now American (female) - Heart.",
            CustomVoices.answerLine(answer("pack_v1_heart")),
        )
        // Sky is not offered, so it cannot be chosen.
        assertEquals("Choose one of the listed voices.", CustomVoices.answerLine(answer("pack_v1_sky")))
        // The owner's old saved 9 is still George; the otter's saved Sky went
        // back to its own voice, and the monkey's own pick (7) is Emma now.
        assertEquals("bm_george", status("carried_over").speaker?.choice)
        val animals = requireNotNull(status("carried_over").faceVoice).animals.associateBy { it.face }
        assertEquals("af_sarah", animals.getValue("seaotter").speaker)
        assertFalse(animals.getValue("seaotter").changed)
        assertEquals("bf_emma", animals.getValue("monkey").speaker)
        assertTrue(animals.getValue("monkey").changed)
        // Every id the PC sends is a voice's name, never a number.
        for (case in voices["status"]!!.jsonObject.keys) {
            val sk = status(case).speaker ?: continue
            assertTrue(case, sk.choices.all { Regex("^([a-z]{2}|mix)(_[a-z]+)?$").matches(it.id) })
        }
    }

    @Test
    fun `Ashby and Clara - listed first with the PC's one plain line, chosen by name like any voice`() {
        val st = requireNotNull(status("pack_v1_blends").speaker)
        assertEquals(listOf("mix_ashby", "mix_clara", "af_heart"), st.choices.map { it.id }.take(3))
        assertEquals(
            listOf("Ashby (made for Jarvis)", "Clara (made for Jarvis)"),
            st.choices.take(2).map { it.label },
        )
        assertTrue(st.choices[0].detail, st.choices[0].detail.startsWith("A warm British butler, calm and a little slower."))
        assertTrue(st.choices[1].detail, st.choices[1].detail.startsWith("A warm woman's voice that leans British."))
        assertTrue("only the two carry a line", st.choices.drop(2).all { it.detail.isEmpty() })
        assertEquals("made and loaded: nothing left to say", "", st.note)
        // Chosen by its name; the PC says so in its own words and no card is raised.
        assertEquals("{\"speaker\":\"mix_ashby\"}", CustomVoices.speakerBody("mix_ashby"))
        assertEquals(
            "Jarvis's built-in voice is now Ashby (made for Jarvis).",
            CustomVoices.answerLine(answer("pack_v1_ashby")),
        )
        assertEquals("mix_ashby", status("pack_v1_ashby_chosen").speaker?.choice)
        // A voice that sounds like the owner is not listed any more, and says why.
        val refused = requireNotNull(status("pack_v1_ashby_refused_listed").speaker)
        assertEquals(listOf("mix_clara", "af_heart"), refused.choices.map { it.id }.take(2))
        val why = "Ashby sounds too close to your own voice, and a voice that sounds like you could pass Jarvis's own voice check. Jarvis will not use it, so the normal voice speaks."
        assertEquals(why, refused.note)
        assertEquals(why, CustomVoices.answerLine(answer("pack_v1_ashby_refused")))
        assertEquals(why, CustomVoices.answerLine(answer("pack_v1_sample_refused")))
        // The old pack: not listed, and the picker says they need the newer pack.
        val old = requireNotNull(status("pack_old").speaker)
        assertTrue(old.choices.none { it.id.startsWith("mix_") })
        assertTrue(old.note, old.note.endsWith("Ashby and Clara, two voices made for Jarvis, need the newer voice pack (Kokoro v1.0)."))
        assertEquals("Choose one of the listed voices.", CustomVoices.answerLine(answer("pack_old_ashby")))
        // No animal is offered either: an animal's list is the pack's own eleven.
        for (case in listOf("pack_v1_blends", "pack_v1_ashby_chosen")) {
            val ids = requireNotNull(status(case).faceVoice).choices.voices.map { it.id }
            assertTrue(case, ids.none { it.startsWith("mix_") })
        }
    }

    @Test
    fun `Hear it - the desktop's words, no card, and one at a time on the PC`() {
        // The same sentences as custom-voices.js (the desktop's
        // tests/custom-voices.mjs reads this file and holds the two together).
        assertEquals("Hear it", CustomVoices.HEAR_LABEL)
        assertEquals("Atlas is busy talking or listening. Try again in a moment.", CustomVoices.HEAR_BUSY)
        assertEquals("Atlas is locked right now. Unlock it, then try again.", CustomVoices.HEAR_LOCKED)
        assertEquals(
            "Your PC cannot play voice samples yet. In PowerShell on the PC, in the Jarvis folder, run: .\\scripts\\apply-patches.ps1 . Then restart Jarvis.",
            CustomVoices.HEAR_UPDATE,
        )
        assertEquals("Playing American (female) - Bella.", CustomVoices.hearPlaying("American (female) - Bella"))
        assertEquals("That was American (female) - Bella.", CustomVoices.hearDone("American (female) - Bella"))
        // Only the voice's name is sent, never any words.
        assertEquals("{\"voice\":\"bm_george\"}", CustomVoices.sampleBody("bm_george"))
        assertEquals("/api/voice/voices/sample", CustomVoices.SAMPLE_PATH)
        // The PC's own refusals, as it says them.
        val bad = answer("sample_bad")
        assertEquals(400, bad.code)
        assertEquals("Choose one of the listed voices.", CustomVoices.sentence(bad.error))
        val busy = answer("sample_busy")
        assertEquals(429, busy.code)
        assertEquals(
            "The PC is still making another voice sample. Try again in a moment.",
            CustomVoices.sentence(busy.error),
        )
    }

    @Test
    fun `Pocket TTS, if it ever replaces ZipVoice, is named in ZipVoice's place`() {
        assertEquals("Pocket TTS, on your PC's processor", CustomVoices.engineWords("pocket"))
        val s = status("fallback")
        val swapped = s.copy(engines = s.engines - "zipvoice" + ("pocket" to CustomVoices.Engine(true, "")))
        val lines = CustomVoices.engineLines(swapped)
        assertEquals("Pocket TTS, on your PC's processor: ready.", lines[1])
        assertFalse(lines.any { it.contains("ZipVoice") })
        assertEquals(3, lines.size)
    }

    @Test
    fun `engine words`() {
        assertEquals("ZipVoice, on your PC's processor", CustomVoices.engineWords("zipvoice"))
        assertTrue(CustomVoices.engineWords("f5").contains("second graphics card"))
        val s = status("speaking_custom")
        assertTrue(CustomVoices.deleteQuestion(s.custom[0], s).endsWith("Atlas goes back to its built-in voice."))
    }

    private fun wav(rate: Int, channels: Int, bits: Int, seconds: Double, format: Int = 1): ByteArray {
        val frame = channels * bits / 8
        val data = (rate * seconds).toInt() * frame
        val out = ByteArrayOutputStream()
        fun le(v: Long, n: Int) { for (i in 0 until n) out.write(((v shr (8 * i)) and 0xFF).toInt()) }
        out.write("RIFF".toByteArray()); le(36L + data, 4); out.write("WAVE".toByteArray())
        out.write("fmt ".toByteArray()); le(16, 4); le(format.toLong(), 2); le(channels.toLong(), 2)
        le(rate.toLong(), 4); le((rate * frame).toLong(), 4); le(frame.toLong(), 2); le(bits.toLong(), 2)
        out.write("data".toByteArray()); le(data.toLong(), 4); out.write(ByteArray(data))
        return out.toByteArray()
    }
}
