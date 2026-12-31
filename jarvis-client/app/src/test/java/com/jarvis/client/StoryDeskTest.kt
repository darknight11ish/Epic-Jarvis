package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Quiz
import com.jarvis.client.net.StoryDesk
import com.jarvis.client.story.Pcm
import java.util.Base64
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The Story desk ([StoryDesk]): reading, sending in pieces, retrying, timing and size limits. */
class StoryDeskTest {
    private fun obj(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject
    private fun ok(extra: String = "") = Quiz.Reply(200, obj("{\"ok\":true$extra}"))
    private fun no(code: Int, said: String) = Quiz.Reply(code, obj("{\"ok\":false,\"said\":\"$said\"}"))

    @Test fun readsTheDeskAndForgivesOddValues() {
        val d = StoryDesk.desk(
            obj(
                """{"ok":true,"state":"ready","people":[{"id":"p_1","name":"Mum","cards":"2","broken":null},7],
                "forms":[{"id":"short","name":"Short story","tip":"One moment."}],
                "prompts":[{"title":"Easy","questions":["Where?"]}],
                "cover_choices":{"feeling":[{"id":"warm","name":"Warm and safe","about":""}]},
                "cover_questions":[{"id":"picture","ask":"One thing?","why":"w"}],"voices":null}""",
            ),
        )!!
        assertEquals("Mum", d.people.single().name)
        assertEquals(2, d.people[0].cards)
        assertEquals("One moment.", d.forms[0].about)
        assertEquals("Where?", d.prompts[0].lines[0])
        assertEquals("warm", d.coverChoices["feeling"]!![0].id)
        assertEquals("picture", d.coverQuestions[0].id)
        assertTrue(d.voices.isEmpty())
        assertNull(StoryDesk.desk(obj("{}")))
        assertNull(StoryDesk.desk(null))
    }

    @Test fun privateCoverLinesAreHeldBackWhileFamilyIsHere() {
        val p = StoryDesk.coverPrompt(obj("""{"look":["Check names.","Go gently."],"private_look":["Go gently."]}"""))
        assertEquals(listOf("Check names."), StoryDesk.looks(p, family = true))
        assertEquals(2, StoryDesk.looks(p, family = false).size)
    }

    @Test fun aKeptOutMomentThatStartsMidLineMarksThatLine() {
        val m = StoryDesk.Mark("m", "r", 8.0, "", true, 9.0, "")
        assertEquals(m, StoryDesk.markFor(listOf(m), 5.0, 16.0))
        assertNull(StoryDesk.markFor(listOf(m), 16.0, 30.0))
        val long = m.copy(at = 2.0, until = 20.0)
        assertEquals(long, StoryDesk.markFor(listOf(long), 16.0, 30.0))
    }

    @Test fun readsTheOfferThePagesSetAsideAndWhoseACardIs() {
        val d = StoryDesk.desk(
            obj("""{"state":"ready","preset_offer":{"line":"Switch?","why":"w",
                "choices":[{"id":"switch","label":"Switch to General"}]}}"""),
        )!!
        assertEquals("switch", d.presetOffer!!.choices.single().id)
        assertEquals("Switch to General", d.presetOffer!!.choices[0].name)
        assertNull(StoryDesk.desk(obj("""{"state":"ready"}"""))!!.presetOffer)
        val p = StoryDesk.person(obj("""{"ok":true,"id":"p_1","pages_aside":[{"id":"g_1","title":"Oops"}]}"""))!!
        assertEquals("Oops", p.pagesAside.single().title)
        assertEquals("Atlas's question", StoryDesk.whoseCard("atlas"))
        assertEquals("your idea", StoryDesk.whoseCard("me"))
    }

    @Test fun readsWhatAtlasAsksInsteadOfGuessing() {
        val p = StoryDesk.person(
            obj("""{"ok":true,"id":"p_1","unsure":[{"id":"speaker:r_1:Speaker 1","kind":"speaker",
                "question":"Who is Speaker 1?","choices":["Rosa"],"rec":"r_1","speaker":"Speaker 1",
                "sample":"We lived by the river.","at":9}]}"""),
        )!!
        assertEquals("Speaker 1", p.unsure.single().speaker)
        assertEquals("Rosa", p.unsure[0].choices[0])
        assertTrue(StoryDesk.person(obj("""{"ok":true,"id":"p_1"}"""))!!.unsure.isEmpty())
    }

    @Test fun readsTypedWordsAndWhichPhotoHasThem() {
        val p = StoryDesk.person(
            obj("""{"ok":true,"id":"p_1","files":[{"id":"x_1","name":"a.jpg","picture":true,"typed":true},
                {"id":"x_2","name":"b.jpg","picture":true}]}"""),
        )!!
        assertTrue(p.files[0].typed)
        assertFalse(p.files[1].typed)
        val t = StoryDesk.typed(obj("""{"ok":true,"state":"done","text":"Dear Ann [?]","sha":"s","marks":1}"""))!!
        assertEquals("done", t.state)
        assertEquals(1, t.marks)
        assertNull(StoryDesk.typed(obj("{}")))
        assertEquals("/api/stories?what=typed&person=p_1&file=x_1", StoryDesk.typedPath("p_1", "x_1"))
    }

    @Test fun readsAPerson() {
        val p = StoryDesk.person(
            obj(
                """{"ok":true,"id":"p_1","name":"Mum","consent":"yes","card":{"waiting":true,"said":"Waiting."},
                "board":[{"id":"c_1","text":"The shop","col":"ask","tag":"place"}],
                "noticed":[{"id":"o_1","quote":"my tin","wait":true,"at":65}],
                "years":{"years":[1950,1962],"gaps":[[1950,1962],[1]]},
                "progress":{"recorded_minutes":12,"board":{"ask":1}},
                "cover":{"feeling":"warm","picture":"A tin"},"pictures":[{"words":"tin","from":"Your board"}]}""",
            ),
        )!!
        assertTrue(p.card.waiting)
        assertTrue(p.noticed[0].wait)
        assertTrue(p.notice)
        assertEquals(listOf(1950 to 1962), p.years.gaps)
        assertEquals(1, p.progress.board["ask"])
        assertEquals("A tin", p.cover["picture"])
        assertEquals("Your board", p.pictures[0].from)
        assertNull(StoryDesk.person(obj("{\"ok\":false}")))
    }

    @Test fun theTreeAndTheCheckIn() {
        val c = StoryDesk.checkIn(
            obj(
                """{"said":"S","lines":["a"],"question":"q","step":"s",
                "tree":{"stage":3,"stages":8,"name":"A sapling","leaves":4,"seed":4294967295},
                "checkin":{"every":"week","days":null,"due":true}}""",
            ),
        )
        assertEquals(3, c.tree.stage)
        assertEquals(4294967295L, c.tree.seed)
        assertNull(c.checkin.days)
        assertTrue(c.checkin.due)
        assertEquals("off", StoryDesk.checkinRow(null).every)
        assertEquals(8, StoryDesk.tree(null).stages)
    }

    @Test fun notAllOfItArrivedStartsAgain() {
        val pc = Pc(mutableListOf(ok(started), ok(), no(409, "Not all."), ok(), ok(started), ok(), ok()))
        assertTrue(send(pc, 5).ok)
        assertEquals("5", obj(pc.sent[2])["bytes"].toString())
        assertEquals("true", obj(pc.sent[3])["cancel"].toString())
        assertEquals("upload_start", verbs(pc)[4])
    }

    @Test fun thePcsSentenceIsKept() {
        val a = StoryDesk.answer(no(409, "That page was changed."))
        assertFalse(a.ok)
        assertEquals("That page was changed.", a.said)
        assertEquals(409, a.code)
        assertEquals(StoryDesk.MISSING, StoryDesk.answer(Quiz.Reply(404, null)).said)
        assertEquals(StoryDesk.UNREADABLE, StoryDesk.answer(Quiz.Reply(500, null)).said)
    }

    @Test fun coverWords() {
        val body = obj(StoryDesk.coverBody("p_1", mapOf("feeling" to "warm", "title" to "Tin", "nonsense" to "x")))
        assertEquals(setOf("do", "person", "feeling", "title"), body.keys)
        val prompt = StoryDesk.coverPrompt(
            obj("""{"prompt":"A","plain":"B","look":["It names: Mum."],"sent":"S","next":["n"],"how":["h"]}"""),
        )
        assertEquals("B", prompt.plain)
        assertEquals(1, prompt.look.size)
        val ideas = StoryDesk.coverIdeas(obj("""{"scenes":[{"name":"n","scene":"s","why":"w"}]}"""))
        assertEquals("s", ideas.scenes[0].scene)
    }

    @Test fun piecesOfAFile() {
        val c = StoryDesk.CHUNK.toLong()
        assertEquals(0, StoryDesk.chunkCount(0))
        assertEquals(1, StoryDesk.chunkCount(c))
        assertEquals(3, StoryDesk.chunkCount(2 * c + 1))
        assertEquals(2 * c to 1, StoryDesk.chunkAt(2 * c + 1, 3))
    }

    /** A stand-in PC: answers in order, and keeps what was sent. */
    private class Pc(private val answers: MutableList<Quiz.Reply?>) {
        val sent = mutableListOf<String>()
        fun post(body: String): Quiz.Reply? {
            sent += body
            return answers.removeAt(0)
        }
    }

    private fun send(pc: Pc, total: Int, state: StoryDesk.SendState = StoryDesk.SendState()) = runBlocking {
        StoryDesk.send(
            startBody = "{\"do\":\"upload_start\"}",
            total = total.toLong(),
            source = { _, length -> ByteArray(length) },
            state = state,
            post = { pc.post(it) },
            pause = {},
        )
    }

    private fun verbs(pc: Pc) = pc.sent.map { obj(it)["do"].toString().trim('"') }
    private val started = ",\"upload\":\"u_1\""

    @Test fun aLostAnswerSendsTheSamePieceAgain() {
        val pc = Pc(mutableListOf(ok(started), null, ok(), ok(), ok(",\"said\":\"Saved.\"")))
        val out = send(pc, StoryDesk.CHUNK + 5)
        assertTrue(out.ok)
        assertEquals("Saved.", out.said)
        assertEquals(
            listOf("upload_start", "upload_chunk", "upload_chunk", "upload_chunk", "upload_finish"), verbs(pc),
        )
        assertEquals(pc.sent[1], pc.sent[2])
    }

    @Test fun aSendThatStoppedCarriesOnWhereItWas() {
        val state = StoryDesk.SendState()
        val first = send(Pc(mutableListOf(ok(started), ok(), null, null, null)), StoryDesk.CHUNK + 5, state)
        assertFalse(first.ok)
        assertEquals(StoryDesk.NO_ANSWER, first.said)
        assertEquals(1, state.seq)
        val pc = Pc(mutableListOf(ok(), ok()))
        assertTrue(send(pc, StoryDesk.CHUNK + 5, state).ok)
        assertEquals(listOf("upload_chunk", "upload_finish"), verbs(pc))
    }

    @Test fun aForgottenUploadStartsOverOnce() {
        val pc = Pc(mutableListOf(ok(started), no(404, "gone"), ok(started), ok(), ok()))
        assertTrue(send(pc, 5).ok)
        assertEquals("upload_start", verbs(pc)[2])
    }

    @Test fun aFinishThatMayHaveWorkedIsNotSentTwice() {
        val pc = Pc(mutableListOf(ok(started), ok(), null, no(404, "gone")))
        val out = send(pc, 5)
        assertFalse(out.ok)
        assertEquals(StoryDesk.MAYBE_SENT, out.said)
    }

    @Test fun aRefusalIsNotRetried() {
        val pc = Pc(mutableListOf(no(413, "Too big.")))
        assertEquals("Too big.", send(pc, 5).said)
        assertEquals(1, pc.sent.size)
    }

    @Test fun retryRules() {
        assertEquals(StoryDesk.Retry.AGAIN, StoryDesk.retryAfter(null, 1, false))
        assertEquals(StoryDesk.Retry.GIVE_UP, StoryDesk.retryAfter(503, 3, false))
        assertEquals(StoryDesk.Retry.RESTART, StoryDesk.retryAfter(409, 1, false))
        assertEquals(StoryDesk.Retry.DONE, StoryDesk.retryAfter(200, 1, true))
        assertEquals(1000L, StoryDesk.retryWaitMs(1))
        assertEquals(4000L, StoryDesk.retryWaitMs(3))
    }

    @Test fun thePiecesOfARecordingFollowOn() {
        fun piece(from: Double, seconds: Double, last: Boolean) =
            StoryDesk.AudioPiece(from, seconds, last, ByteArray(0))
        assertEquals(30.0, StoryDesk.nextFrom(piece(15.0, 15.0, false), null)!!, 0.001)
        assertNull(StoryDesk.nextFrom(piece(15.0, 4.0, true), null))
        assertNull(StoryDesk.nextFrom(piece(0.0, 15.0, false), 12.0))
        assertNull(StoryDesk.nextFrom(piece(0.0, 0.0, false), null))
    }

    @Test fun theDictationClipHasASizeLimit() {
        val seventyFive = 44 + 75 * 16_000 * 2
        assertTrue(StoryDesk.dictationFits(seventyFive))
        assertFalse(StoryDesk.dictationFits(StoryDesk.DICTATE_MAX_BYTES + 1))
        assertFalse(StoryDesk.dictationFits(44))
    }

    @Test fun readsAWav() {
        val wav = com.jarvis.client.audio.Wav.encode(ShortArray(1600))
        val pcm = Pcm.read(wav)
        assertNotNull(pcm)
        assertEquals(16_000, pcm!!.rate)
        assertEquals(1600, pcm.frames)
        assertEquals(100, pcm.first(100).frames)
        assertEquals(0, pcm.first(-5).frames)
        assertNull(Pcm.read(ByteArray(10)))
        assertNull(Pcm.read(ByteArray(60)))
        val piece = StoryDesk.audioPiece(
            obj("{\"from\":0,\"seconds\":0.1,\"last\":true,\"wav\":\"${Base64.getEncoder().encodeToString(wav)}\"}"),
        )!!
        assertEquals(wav.size, piece.wav.size)
    }

    @Test fun readsABookAndTheChatAskForOne() {
        val b = StoryDesk.book(
            obj(
                """{"ok":true,"width":396,"height":612,"font":"Times New Roman","size":"digest","said":"2 pages.",
                "warnings":["Ask Tomas."],"pages":[{"kind":"cover","lines":[{"y":180.5,"s":26.4,
                "r":[[60.2,40,1,"Rosa"],[1,2]]}]},{"kind":"blank","lines":[]}]}""",
            ),
        )!!
        assertEquals(2, b.pages.size)
        val run = b.pages[0][0].runs.single()
        assertEquals("Rosa", run.text)
        assertEquals(1, run.style)
        assertEquals(60.2f, run.x, 0.01f)
        assertEquals(listOf("Ask Tomas."), b.warnings)
        assertNull(StoryDesk.book(obj("{}")))
        assertEquals(
            "story-book:p_75f9577a1637cf7a",
            StoryDesk.bookFromRoute("""{"open_brain":"stories","story_book":"p_75f9577a1637cf7a"}"""),
        )
        assertNull(StoryDesk.bookFromRoute("""{"story_book":"../x"}"""))
        assertNull(StoryDesk.bookFromRoute("""{"quick":"story_checkin"}"""))
        assertNull(StoryDesk.bookFromRoute(null))
    }

    @Test fun copyingStopsAtTheMostThePcTakes() {
        fun copy(size: Int, max: Long): Pair<Boolean, Int> {
            val out = java.io.ByteArrayOutputStream()
            val fitted = StoryDesk.copyUpTo(ByteArray(size).inputStream(), out, max)
            return fitted to out.size()
        }
        assertEquals(true to 100, copy(100, 100))
        assertEquals(false to 0, copy(101, 100))
        val (fitted, kept) = copy(500_000, 200_000)
        assertFalse(fitted)
        assertTrue(kept <= 200_000)
    }
}
