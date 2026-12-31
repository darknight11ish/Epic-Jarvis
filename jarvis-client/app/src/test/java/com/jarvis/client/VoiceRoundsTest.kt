package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.VoiceStrict
import com.jarvis.client.net.VoiceTrainingLast
import com.jarvis.client.voice.VoiceRounds
import com.jarvis.client.voice.VoiceTraining
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Train my voice" in rounds: which rounds, what is sent, and "record them
 * again" - against the PC's real statuses and answers
 * (`contract/phone-voice-cases.json`, tools/gen_phone_voice_cases.py).
 */
class VoiceRoundsTest {

    private val strict: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/phone-voice-cases.json")) {
            "contract/phone-voice-cases.json is missing - run tools/gen_phone_voice_cases.py"
        }.readText()
        (JarvisJson.parseToJsonElement(text) as JsonObject)["strict"]!!.jsonObject
    }

    private fun view(case: String) = VoiceStrict.parse(strict["status"]!!.jsonObject[case]!!.jsonObject)

    private fun answer(case: String): VoiceStrict.Answer {
        val a = strict["answers"]!!.jsonObject[case]!!.jsonObject
        return VoiceStrict.answer(a["status"]!!.jsonPrimitive.int, a["body"]!!.jsonObject)
    }

    private val older = VoiceStrict.View()

    private fun clips(n: Int) = List(n) { byteArrayOf(it.toByte(), 1, 2) }

    // ------------------------------------------------------------ the plan --

    @Test
    fun `very strict gets one round per PC condition, using the PC's phrases`() {
        val p = VoiceRounds.plan(view("strong_untrained"))
        assertEquals(VoiceRounds.Kind.EXTENDED, p.kind)
        assertEquals(listOf(1, 2, 3, 4), p.rounds.map { it.number })
        assertTrue(p.rounds.all { it.sentences == p.phrases.indices.toList() })
        assertEquals("the PC's balanced phrases, not the old hardcoded twelve", 12, p.phrases.size)
        assertEquals(48, p.total)
        assertFalse(p.add)
    }

    @Test
    fun `balanced keeps today's single round`() {
        val p = VoiceRounds.plan(view("balanced"))
        assertEquals(VoiceRounds.Kind.SINGLE, p.kind)
        assertEquals(1, p.rounds.size)
    }

    @Test
    fun `an older PC keeps today's single round, sent the old way`() {
        val p = VoiceRounds.plan(older)
        assertEquals(VoiceRounds.Kind.SINGLE_OLD, p.kind)
        val body = JarvisJson.parseToJsonElement(VoiceRounds.body(p, 0, clips(12), "phone")).jsonObject
        assertEquals(setOf("mic", "clips"), body.keys)
        assertNull(VoiceRounds.more(older, 2))
    }

    // ------------------------------------------------- the "Hey Atlas" lines --

    private fun wakeLines(list: List<String>) = list.filter { it.startsWith("Hey Atlas, ") }

    @Test
    fun `this PC's phrases carry four Hey Atlas sentences, and the phone records them`() {
        val v = view("strong_untrained")
        assertEquals(4, wakeLines(v.readPhrases).size)
        assertEquals(v.readPhrases, VoiceRounds.phrases(v))
    }

    @Test
    fun `an older PC's phrases with no Hey Atlas get the phrase put in front`() {
        val plain = listOf(
            "The blue boat floats slowly.", "Please speak clearly.", "My eyes see a fire.",
            "She sells fresh fish.", "Six thick sticks.", "Judge the fox.", "Light the lamp.",
            "Rain falls on the roof.", "The train leaves.", "On the way home.",
            "Please remember the folder.", "It was a cold morning.",
        )
        val v = view("strong_untrained").copy(readPhrases = plain)
        val got = VoiceRounds.phrases(v)
        assertEquals(12, got.size)
        assertEquals(4, wakeLines(got).size)
        assertEquals("Hey Atlas, please speak clearly.", got[1])
        assertEquals("Hey Atlas, six thick sticks.", got[4])
        assertEquals("the other eight are word for word", 8, got.count { it in plain })
        // Every kind of training reads the same list, so clip numbers agree.
        assertEquals(got, VoiceRounds.plan(v).phrases)
        assertEquals(got, VoiceRounds.more(v, 1)!!.phrases)
        assertTrue(wakeLines(VoiceRounds.phrases(v.copy(readPhrases = plain.take(3)))).size >= 2)
    }

    @Test
    fun `the last-training line says when the Hey Atlas check was kept or is still being built`() {
        fun line(wake: String) = VoiceTraining.lastLine(
            VoiceTrainingLast(outcome = "enrolled", samples = 12, wakeCheck = wake),
        )!!
        val kept = line("kept the one you had: \"Hey Atlas\" was heard in 0 of the sentences")
        assertTrue(kept, "could not be built" in kept && "earlier one is still used" in kept)
        assertTrue(kept, "heard in 0 of the sentences" in kept)
        assertTrue("still being built" in line("being built from the same sentences"))
        assertTrue("was not built (no reason)." in line("not built: no reason"))
    }

    // ---------------------------------------------------------- the bodies --

    @Test
    fun `rounds are held until the last, which finishes - one card`() {
        val p = VoiceRounds.plan(view("strong_untrained"))
        for (i in 0..3) {
            val b = JarvisJson.parseToJsonElement(VoiceRounds.body(p, i, clips(12), "phone")).jsonObject
            assertEquals("train", b["mode"]!!.jsonPrimitive.content)
            assertEquals(i + 1, b["round"]!!.jsonPrimitive.int)
            assertEquals("phone", b["mic"]!!.jsonPrimitive.content)
            assertEquals(false, b["add"]!!.jsonPrimitive.boolean)
            assertEquals(i == 3, b["finish"]!!.jsonPrimitive.boolean)
            assertEquals(12, b["clips"]!!.jsonArray.size)
        }
        assertEquals("Send round 1 to your PC", VoiceRounds.sendLabel(p, 0))
        assertEquals("Send the last round and finish", VoiceRounds.sendLabel(p, 3))
    }

    @Test
    fun `train more adds, in the condition chosen`() {
        val p = VoiceRounds.more(view("trained_three_rounds"), 2)!!
        assertEquals(VoiceRounds.Kind.MORE, p.kind)
        assertTrue(p.add)
        val b = JarvisJson.parseToJsonElement(VoiceRounds.body(p, 0, clips(12), "phone")).jsonObject
        assertEquals(2, b["round"]!!.jsonPrimitive.int)
        assertEquals(true, b["add"]!!.jsonPrimitive.boolean)
        assertEquals(true, b["finish"]!!.jsonPrimitive.boolean)
        assertEquals("More recordings: about two to three metres away, on a table",
            VoiceRounds.roundTitle(p, 0, view("trained_three_rounds")))
    }

    @Test
    fun `cancel is the PC's own body`() {
        val b = JarvisJson.parseToJsonElement(VoiceStrict.CANCEL_BODY).jsonObject
        assertEquals(JsonPrimitive("train"), b["mode"])
        assertEquals(JsonPrimitive(true), b["cancel"])
    }

    // --------------------------------------------------------- the answers --

    @Test
    fun `a held round is not a card - the PC's own words say what is next`() {
        val a = answer("train_round_held")
        assertEquals(200, a.code)
        assertTrue(a.accepted)
        assertFalse(a.pending)
        assertEquals(2, a.nextRound)
        assertEquals(12, a.held!!.clips)
        val p = VoiceRounds.plan(view("strong_untrained"))
        assertEquals(
            "Round 1 is kept on your PC, in memory only. Next: round 2, about two to three " +
                "metres away, on a table. Nothing changes until you finish and approve the card.",
            VoiceRounds.heldLine(a, p, 0),
        )
    }

    @Test
    fun `the last round raises the card, and is said so`() {
        val a = answer("train_finish_waiting")
        assertEquals(202, a.code)
        assertTrue(a.accepted)
        assertTrue(a.pending)
        assertEquals("Approve the card on your PC or phone to finish. Nothing changes until you do.",
            VoiceRounds.finishedLine(a))
        assertEquals("kind enroll, waiting", "kind ${view("training_card_waiting").pendingKind}, waiting")
    }

    @Test
    fun `a 202 is a card, even when the PC's body says it was already answered`() {
        // Real answer: the card was raised and answered at once (pending false in the body).
        val a = answer("train_finish")
        assertEquals(202, a.code)
        assertTrue(a.pending)
        assertTrue(a.accepted)
    }

    @Test
    fun `refusals are the PC's sentences, and a held training elsewhere can be cancelled`() {
        val other = answer("train_other_session")
        assertFalse(other.accepted)
        assertEquals(
            "Another training is being recorded (for your phone's microphone) - finish it or " +
                "cancel it first. Tap Cancel to delete what your PC is holding and start again.",
            VoiceRounds.otherSessionLine(other),
        )
        assertNull(VoiceRounds.otherSessionLine(answer("train_card_waiting")))
        val bad = answer("train_bad_clip")
        assertEquals(400, bad.code)
        assertFalse(bad.accepted)
        val needs = answer("train_needs_model")
        assertTrue(needs.needsModel)
        assertFalse(needs.accepted)
        assertEquals("Cancelled. The recordings were deleted.", VoiceRounds.cancelledLine(answer("train_cancel")))
        assertEquals("Cancelled. There was nothing held to delete.",
            VoiceRounds.cancelledLine(answer("train_cancel_nothing")))
    }

    // ------------------------------------------------------ record again --

    @Test
    fun `the left-out clip is named as the sentence it was`() {
        val v = view("trained_three_rounds")
        val sent = VoiceRounds.plan(view("strong_untrained"))
        assertEquals(
            "Your PC left out 1 recording because it did not sound like the rest: round 2, " +
                "\"${sent.phrases[4]}\".",
            VoiceRounds.outliersLine(v.last, sent),
        )
        // Not knowing what was sent: only how many.
        assertEquals("Your PC left out 1 recording because it did not sound like the rest.",
            VoiceRounds.outliersLine(v.last, null))
    }

    @Test
    fun `record them again - exactly those, topped up to the PC's minimum, added`() {
        val v = view("trained_three_rounds")
        val sent = VoiceRounds.plan(view("strong_untrained"))
        val redo = VoiceRounds.redo(v, v.last, sent)!!
        assertEquals(VoiceRounds.Kind.REDO, redo.kind)
        assertTrue(redo.add)
        assertEquals(1, redo.rounds.size)
        assertEquals(2, redo.rounds[0].number)
        // Clip 5 is sentence index 4; then the next two, so the PC's 3-clip minimum is met.
        assertEquals(listOf(4, 5, 6), redo.rounds[0].sentences)
        val b = JarvisJson.parseToJsonElement(VoiceRounds.body(redo, 0, clips(3), "phone")).jsonObject
        assertEquals(true, b["add"]!!.jsonPrimitive.boolean)
        assertEquals(2, b["round"]!!.jsonPrimitive.int)
        assertEquals(true, b["finish"]!!.jsonPrimitive.boolean)
        // A redo of a redo maps clip numbers through the redo's own sentences.
        val again = VoiceRounds.redo(v, VoiceStrict.Last("enrolled", outliers = listOf(VoiceStrict.Outlier(2, 2))), redo)!!
        assertEquals(5, again.rounds[0].sentences.first())
    }

    @Test
    fun `nothing to redo after a failed training, without knowing what was sent, or on an older PC`() {
        val failed = view("failed_outliers")
        assertEquals("failed", failed.last!!.outcome)
        assertEquals(6, failed.last.outliers.size)
        val sent = VoiceRounds.plan(view("strong_untrained"))
        assertNull(VoiceRounds.redo(failed, failed.last, sent))
        assertNull(VoiceRounds.outliersLine(failed.last, sent))
        val v = view("trained_three_rounds")
        assertNull(VoiceRounds.redo(v, v.last, null))
        assertNull(VoiceRounds.redo(older, v.last, sent))
        // A clip number the phone never sent: no guessing.
        assertNull(VoiceRounds.redo(v, VoiceStrict.Last("enrolled", outliers = listOf(VoiceStrict.Outlier(2, 40))), sent))
    }

    @Test
    fun `send is blocked until every sentence is recorded, and on a stale link only for the card`() {
        val p = VoiceRounds.plan(view("strong_untrained"))
        assertEquals(VoiceRounds.Kind.EXTENDED, p.kind)
        assertEquals("Record all 12 sentences first (5 done).", VoiceRounds.sendBlocker(p, 0, 5, 20f, null))
        val stale = "Not connected to the desktop, so this cannot be delivered."
        // Rounds 1 to 3 are only held in memory on the PC: no card, so they
        // go on a stale link, like the desktop's (only `finish` is held).
        assertNull(VoiceRounds.sendBlocker(p, 0, 12, 30f, stale))
        assertNull(VoiceRounds.sendBlocker(p, 1, 12, 30f, stale))
        assertNull(VoiceRounds.sendBlocker(p, 2, 12, 30f, stale))
        // Round 4 carries `finish` and raises the one card: held.
        assertEquals(stale, VoiceRounds.sendBlocker(p, 3, 12, 30f, stale))
        assertNotNull(VoiceRounds.sendBlocker(p, 0, 12, 81f, null))
        assertNull(VoiceRounds.sendBlocker(p, 0, 12, 30f, null))
        // A one-round plan's only round raises the card: held.
        val one = listOf(VoiceRounds.Round(1, VoiceTraining.SENTENCES.indices.toList()))
        for (kind in listOf(VoiceRounds.Kind.SINGLE, VoiceRounds.Kind.SINGLE_OLD, VoiceRounds.Kind.MORE)) {
            val plan = VoiceRounds.Plan(kind, one)
            assertTrue(kind.name, VoiceRounds.raisesCard(plan, 0))
            assertEquals(kind.name, stale, VoiceRounds.sendBlocker(plan, 0, 12, 30f, stale))
        }
        assertFalse(VoiceRounds.raisesCard(p, 0))
        assertTrue(VoiceRounds.raisesCard(p, 3))
    }

    @Test
    fun `a later round is not sent when the PC no longer holds the earlier ones`() {
        val p = VoiceRounds.plan(view("strong_untrained"))
        val held = view("round_held").session
        // Round 2 after round 1 is held: fine.
        assertNull(VoiceRounds.lostRounds(p, 1, held))
        // Round 3 when only round 1 is held (round 2 was lost): refused.
        assertNotNull(VoiceRounds.lostRounds(p, 2, held))
        // Nothing held any more (15 minutes passed): refused, in words.
        val gone = VoiceRounds.lostRounds(p, 1, view("cancelled").session)!!
        assertTrue(gone, gone.contains("15 minutes"))
        // The first round never needs anything held.
        assertNull(VoiceRounds.lostRounds(p, 0, null))
        // A held training of the other kind (adding) is not this one's rounds.
        assertNotNull(VoiceRounds.lostRounds(p, 1, held!!.copy(add = true)))
    }

    @Test
    fun `an unfinished training on the PC can be picked up at the next round`() {
        val v = view("round_held")
        val (plan, next) = VoiceRounds.resume(v, "phone")!!
        assertEquals(VoiceRounds.Kind.EXTENDED, plan.kind)
        assertEquals(1, next)
        assertEquals(
            "Your PC is holding an unfinished training (round 1, 12 recordings) in its memory. " +
                "It deletes them by itself 15 minutes after the last round arrived.",
            VoiceRounds.unfinishedLine(v),
        )
        // Not a training this phone can continue: another microphone, or one that adds.
        assertNull(VoiceRounds.resume(v, "desktop"))
        assertNull(VoiceRounds.resume(v.copy(session = v.session!!.copy(add = true)), "phone"))
        assertNull(VoiceRounds.resume(view("strong_untrained"), "phone"))
        assertNull(VoiceRounds.unfinishedLine(view("strong_untrained")))
    }

    /**
     * Field test 2026-12-18, finding 10: round 4's last part failed, the PC
     * held 45 recordings (three whole rounds and 9 of round 4's 12), and the
     * screen offered only "Delete them". A part-held round is not done.
     */
    @Test
    fun `a round the PC holds only part of is recorded again, not skipped`() {
        val v = view("round_held")
        val s = v.session!!
        val whole = s.rounds.first()
        val three = listOf(whole, whole.copy(round = 2), whole.copy(round = 3))
        val partFour = v.copy(session = s.copy(rounds = three + whole.copy(round = 4, clips = 9), clips = 45))
        val (plan, next) = VoiceRounds.resume(partFour, "phone")!!
        assertEquals(VoiceRounds.Kind.EXTENDED, plan.kind)
        assertEquals("round 4, the part-held one, is next", 3, next)
        // All four whole: nothing left to record here.
        val allFour = v.copy(session = s.copy(rounds = three + whole.copy(round = 4), clips = 48))
        assertNull(VoiceRounds.resume(allFour, "phone"))
    }

    @Test
    fun `the words for very strict's first training say four conditions and one card`() {
        val p = VoiceRounds.plan(view("strong_untrained"))
        val words = VoiceRounds.intro(p, view("strong_untrained"))
        assertTrue(words, words.contains("4 times"))
        assertTrue(words, words.contains("normal, close to the microphone"))
        assertTrue(words, words.contains("another room, or at a different time of day"))
        assertTrue(VoiceRounds.introDetail(p).contains("ONE approval card"))
        assertEquals("Round 2 of 4: about two to three metres away, on a table",
            VoiceRounds.roundTitle(p, 1, view("strong_untrained")))
    }

    // ------------------------------------------- a round sent in small parts --
    // 2026-12-09: twelve clips in ONE request (about 4 MB) never finished
    // reaching the PC over the owner's private link - the PC logged nothing and
    // raised no card - so a long round goes in parts of at most three clips.

    @Test
    fun `a round is cut into even parts of at most three clips, the biggest first`() {
        for (n in 1..12) {
            val parts = VoiceRounds.split(clips(n))
            assertEquals("every clip goes out once, in order", clips(n).map { it[0] }, parts.flatten().map { it[0] })
            if (n <= VoiceRounds.ONE_REQUEST_CLIPS) {
                assertEquals("a short round is still one request", 1, parts.size)
            } else {
                assertTrue("n=$n parts of at most three", parts.all { it.size <= VoiceRounds.MAX_PART_CLIPS })
                assertTrue("n=$n the first part has the PC's minimum of three", parts.first().size >= 3)
                assertTrue("n=$n sizes differ by at most one", parts.maxOf { it.size } - parts.minOf { it.size } <= 1)
            }
        }
        assertEquals(listOf(3, 3, 3, 3), VoiceRounds.split(clips(12)).map { it.size })
    }

    @Test
    fun `parts go first without append, then with it, then a bare finish raises the card`() {
        val p = VoiceRounds.plan(view("balanced"))
        val sent = VoiceRounds.bodies(p, 0, clips(12), "phone", parts = true)
            .map { JarvisJson.parseToJsonElement(it).jsonObject }
        assertEquals(5, sent.size)
        assertEquals(listOf(null, true, true, true), sent.take(4).map { it["append"]?.jsonPrimitive?.boolean })
        assertTrue("no part raises the card", sent.take(4).all { !it["finish"]!!.jsonPrimitive.boolean })
        assertEquals(listOf(3, 3, 3, 3), sent.take(4).map { it["clips"]!!.jsonArray.size })
        val fin = sent.last()
        assertTrue(fin["finish"]!!.jsonPrimitive.boolean)
        assertNull("the request that raises the card carries no recordings", fin["clips"])
        assertEquals("phone", fin["mic"]!!.jsonPrimitive.content)
    }

    @Test
    fun `an earlier round of a longer training is sent in parts but never finishes`() {
        val p = VoiceRounds.plan(view("strong_untrained"))
        val sent = VoiceRounds.bodies(p, 1, clips(12), "phone", parts = true)
            .map { JarvisJson.parseToJsonElement(it).jsonObject }
        assertEquals(4, sent.size)
        assertTrue(sent.all { it["round"]!!.jsonPrimitive.int == 2 && !it["finish"]!!.jsonPrimitive.boolean })
    }

    @Test
    fun `one body, as before, for a short round, an older PC or a PC that does not say parts`() {
        val balanced = VoiceRounds.plan(view("balanced"))
        assertEquals(1, VoiceRounds.bodies(balanced, 0, clips(12), "phone", parts = false).size)
        assertEquals(1, VoiceRounds.bodies(balanced, 0, clips(4), "phone", parts = true).size)
        val one = JarvisJson.parseToJsonElement(VoiceRounds.bodies(balanced, 0, clips(12), "phone", parts = false).single()).jsonObject
        assertNull("no append key: the body is exactly what it was", one["append"])
        assertEquals(12, one["clips"]!!.jsonArray.size)
        assertTrue(one["finish"]!!.jsonPrimitive.boolean)
        assertEquals(1, VoiceRounds.bodies(VoiceRounds.plan(older), 0, clips(12), "phone", parts = true).size)
    }

    @Test
    fun `the PC says whether it takes parts`() {
        assertTrue(view("balanced").parts)
        assertFalse("an older PC does not say it", older.parts)
    }
}
