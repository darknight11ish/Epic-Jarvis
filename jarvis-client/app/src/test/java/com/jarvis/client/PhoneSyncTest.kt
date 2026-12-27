package com.jarvis.client

import com.jarvis.client.offline.PcWaitStore
import com.jarvis.client.offline.PhoneNotes
import com.jarvis.client.offline.PhoneSyncList
import com.jarvis.client.offline.PhoneSyncRules
import com.jarvis.client.offline.PhoneSyncRules.Result
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's "to send" list (offline/PhoneSync.kt): order, ids, answers and the one line. */
class PhoneSyncTest {

    private class Store : PcWaitStore {
        var text: String? = null
        override fun read(): String? = text
        override fun write(text: String) {
            this.text = text
        }
    }

    private var now = 1_000_000_000L
    private var n = 0

    private fun list(store: Store = Store()) = PhoneSyncList(store, { now }, { "id-%08d".format(++n) })

    private fun ok(id: String, state: String, why: String? = null, job: String? = null, due: Double? = null) =
        Result(id, state, why, job, due)

    @Test
    fun ringsGoFirstThenNotesThenChats() {
        val l = list()
        l.addChat("q", "a")
        l.adoptNotes(listOf(PhoneNotes.Note("milk", 5L)))
        l.addRing("reminder", "call Mom", now + 60_000)
        assertEquals(listOf("reminder", "note", "chat"), l.nextBatch().map { it.kind })
    }

    @Test
    fun aNoteKeepsOneIdAndIsListedOnce() {
        val note = PhoneNotes.Note("milk", 5L)
        val l = list()
        l.adoptNotes(listOf(note))
        l.adoptNotes(listOf(note))
        assertEquals(1, l.state.value.items.size)
        assertEquals(PhoneSyncList.noteId(note), l.state.value.items[0].id)
        assertTrue(Regex("[A-Za-z0-9_-]{8,64}").matches(PhoneSyncList.noteId(note)))
    }

    @Test
    fun whatThePcHasLeavesTheListAndItsRingIsNotRungTwice() {
        val l = list()
        l.addRing("reminder", "call Mom", now + 60_000)
        val id = l.state.value.items[0].id
        val saved = l.apply(listOf(ok(id, "saved", job = "s123", due = now / 1000.0 + 60)))
        assertEquals(1, saved.size)
        assertTrue(l.state.value.items.isEmpty())
        assertEquals("s123", l.state.value.rung.single().job)
    }

    @Test
    fun aNoIsHeldUntilTryAgainAndDontSendKeepsANoteOnThePhone() {
        val note = PhoneNotes.Note("x", 1L)
        val l = list()
        l.adoptNotes(listOf(note))
        val id = PhoneSyncList.noteId(note)
        l.apply(listOf(ok(id, "refused", why = "you said no on the card")))
        assertTrue(l.nextBatch().isEmpty())
        l.tryAgain(id)
        assertTrue(l.nextBatch().single().retry)
        l.forget(id)
        l.adoptNotes(listOf(note))
        assertTrue(l.state.value.items.isEmpty())
    }

    @Test
    fun theListSurvivesARestart() {
        val store = Store()
        list(store).addRing("timer", "", now + 1000)
        assertEquals("timer", list(store).state.value.items.single().kind)
    }

    @Test
    fun theOneLineSaysWhatWentAndWhatDidNot() {
        val before = listOf(
            PhoneSyncList.Item("a1", "reminder", "r", 1, due = 2),
            PhoneSyncList.Item("a2", "reminder", "r2", 1, due = 2),
            PhoneSyncList.Item("a3", "note", "n", 1),
            PhoneSyncList.Item("a4", "alarm", "", 1, due = 2),
        )
        val line = PhoneSyncRules.summary(
            before,
            listOf(ok("a1", "saved"), ok("a2", "saved"), ok("a3", "kept", why = "no note app is set up on your PC"), ok("a4", "rang")),
        )
        assertEquals(
            "Back with your PC. Sent 2 reminders. 1 alarm had already rung on this phone. " +
                "1 note stays on this phone: no note app is set up on your PC.",
            line,
        )
    }

    @Test
    fun theSameProblemIsNotSaidAgain() {
        val before = listOf(PhoneSyncList.Item("a1", "note", "n", 1, why = "no note app is set up on your PC"))
        assertNull(PhoneSyncRules.summary(before, listOf(ok("a1", "kept", why = "no note app is set up on your PC"))))
        assertNotNull(PhoneSyncRules.summary(before, listOf(ok("a1", "saved"))))
    }

    @Test
    fun theRequestCarriesSecondsAndTheAnswerIsRead() {
        val body = PhoneSyncRules.body(listOf(PhoneSyncList.Item("a1", "reminder", "t", 2000, due = 5000)))
        assertTrue(body, "\"due\":5.0" in body && "\"made\":2.0" in body)
        val answer = Json.parseToJsonElement(
            "{\"ok\":true,\"results\":[{\"id\":\"a1\",\"state\":\"saved\",\"job\":\"s1\",\"due\":5.0}]}",
        ) as JsonObject
        assertEquals(listOf(Result("a1", "saved", null, "s1", 5.0)), PhoneSyncRules.results(answer))
        assertNull(PhoneSyncRules.results(Json.parseToJsonElement("{\"ok\":false}") as JsonObject))
    }

    @Test
    fun anOldPcIsSaidOnce() {
        val l = list()
        l.pcTooOld()
        l.dismissSummary()
        l.pcTooOld()
        assertNull(l.state.value.summary)
    }

    @Test
    fun aDroppedNoteStaysOnThePhoneAndIsNotSentAgain() {
        val note = PhoneNotes.Note("x", 1L)
        val l = list()
        l.adoptNotes(listOf(note))
        l.apply(listOf(ok(PhoneSyncList.noteId(note), "dropped", why = "it could not be read")))
        l.adoptNotes(listOf(note))
        assertTrue(l.state.value.items.isEmpty())
    }
}
