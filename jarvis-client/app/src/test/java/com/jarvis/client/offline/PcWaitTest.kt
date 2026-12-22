package com.jarvis.client.offline

import com.jarvis.client.localai.LocalAiFlagStore
import com.jarvis.client.net.Provenance
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The waiting list for the PC: what is kept, what is sent once, and what is never resent. */
class PcWaitTest {

    private class MemStore(var text: String? = null) : PcWaitStore {
        override fun read() = text
        override fun write(text: String) { this.text = text }
    }

    private class Flags : LocalAiFlagStore {
        val map = HashMap<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean) = map[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) { map[key] = value }
    }

    private var clock = 1_000_000L
    private fun list(store: PcWaitStore = MemStore()) = PcWaitList(store) { clock }

    @Test fun only_a_send_the_pc_surely_missed_is_kept() {
        for (k in listOf("pc_unreachable", "jarvis_not_running", "name_not_found", "device_offline")) {
            assertTrue(k, PcWaitRules.surelyNotArrived(k))
        }
        // A broken connection may have delivered it: never kept for a second send.
        assertFalse(PcWaitRules.surelyNotArrived("connection_dropped"))
        assertFalse(PcWaitRules.surelyNotArrived("timeout"))
        assertFalse(PcWaitRules.surelyNotArrived(null))
    }

    @Test fun only_typed_or_pasted_words_are_kept() {
        assertTrue(PcWaitRules.keeps(Provenance.TYPED, false, false, false))
        assertTrue(PcWaitRules.keeps(Provenance.PASTED, false, false, false))
        // Words the phone heard are not passed off as typed on the PC.
        assertFalse(PcWaitRules.keeps(Provenance.VOICE, false, false, false))
        assertFalse(PcWaitRules.keeps(Provenance.SHARED, false, false, false))
        assertFalse(PcWaitRules.keeps(Provenance.PICTURE_CAPTION, false, false, false))
        assertFalse(PcWaitRules.keeps(Provenance.TYPED, true, false, false))
        assertFalse(PcWaitRules.keeps(Provenance.TYPED, false, true, false))
        assertFalse(PcWaitRules.keeps(Provenance.TYPED, false, false, true))
    }

    @Test fun add_refuses_empty_long_and_full() {
        val l = list()
        assertEquals(PcWaitList.Add.EMPTY, l.add("   ", Provenance.TYPED))
        assertEquals(PcWaitList.Add.TOO_LONG, l.add("x".repeat(PcWaitList.MAX_CHARS + 1), Provenance.TYPED))
        repeat(PcWaitList.MAX_ITEMS) { assertEquals(PcWaitList.Add.ADDED, l.add("m$it", Provenance.TYPED)) }
        assertEquals(PcWaitList.Add.FULL, l.add("one more", Provenance.TYPED))
        assertEquals(PcWaitList.MAX_ITEMS, l.state.value.items.size)
    }

    @Test fun the_list_survives_a_restart_in_order() {
        val store = MemStore()
        val a = list(store)
        a.add("first", Provenance.TYPED)
        a.add("second", Provenance.PASTED)
        val b = list(store)
        assertEquals(listOf("first", "second"), b.state.value.items.map { it.text })
        // New ids never reuse an old one, so a stale tap cannot remove the wrong message.
        b.add("third", Provenance.TYPED)
        assertEquals(3, b.state.value.items.map { it.id }.toSet().size)
    }

    @Test fun a_damaged_file_starts_empty_instead_of_crashing() {
        val l = list(MemStore("{not json"))
        assertTrue(l.state.value.items.isEmpty())
    }

    @Test fun auto_send_takes_one_at_a_time_and_each_leaves_the_list() {
        val l = list()
        l.add("a", Provenance.TYPED)
        l.add("b", Provenance.TYPED)
        assertNull(l.takeNextAuto(auto = false))
        val first = l.takeNextAuto(auto = true)!!
        assertEquals("a", first.text)
        assertEquals(listOf("b"), l.state.value.items.map { it.text })
    }

    @Test fun putting_back_restores_the_front_and_never_duplicates() {
        val l = list()
        l.add("a", Provenance.TYPED)
        l.add("b", Provenance.TYPED)
        val a = l.takeNextAuto(true)!!
        l.putBack(a)
        l.putBack(a)
        assertEquals(listOf("a", "b"), l.state.value.items.map { it.text })
    }

    @Test fun a_hold_stops_auto_send_until_the_owner_taps() {
        val l = list()
        l.add("a", Provenance.TYPED)
        l.add("b", Provenance.TYPED)
        l.hold(PcWaitList.Hold.UNSURE)
        assertNull(l.takeNextAuto(true))
        val b = l.state.value.items[1]
        assertEquals("b", l.takeById(b.id)!!.text)
        assertEquals(PcWaitList.Hold.NONE, l.state.value.hold)
        // A hold on an empty list means nothing.
        l.remove(l.state.value.items[0].id)
        l.hold(PcWaitList.Hold.FAILED)
        assertEquals(PcWaitList.Hold.NONE, l.state.value.hold)
    }

    @Test fun a_day_old_message_waits_for_a_tap_and_blocks_those_behind_it() {
        val l = list()
        l.add("old", Provenance.TYPED)
        clock += PcWaitList.MAX_AGE_MS + 1
        l.add("new", Provenance.TYPED)
        assertTrue(l.stale(l.state.value.items[0]))
        assertNull(l.takeNextAuto(true))
        assertEquals("old", l.takeById(l.state.value.items[0].id)!!.text)
        assertEquals("new", l.takeNextAuto(true)!!.text)
    }

    @Test fun settings_default_on_and_are_kept() {
        val f = Flags()
        val s = PcWaitSettings(f)
        assertTrue(s.keep)
        assertTrue(s.auto)
        val before = PcWaitSettings.changes.value
        s.auto = false
        assertFalse(PcWaitSettings(f).auto)
        assertTrue(PcWaitSettings.changes.value > before)
        assertTrue(PcWaitRules.sendsWithoutLink(linkUp = false, keepOn = true))
        assertFalse(PcWaitRules.sendsWithoutLink(linkUp = false, keepOn = false))
        assertFalse(PcWaitRules.sendsWithoutLink(linkUp = true, keepOn = true))
    }

    @Test fun the_words_say_what_happens() {
        assertTrue(PcWaitWords.saved(true).contains("by itself"))
        assertTrue(PcWaitWords.saved(false).contains("Tap Send"))
        assertNull(PcWaitWords.holdLine(PcWaitList.Hold.NONE))
        assertTrue(PcWaitWords.holdLine(PcWaitList.Hold.UNSURE)!!.contains("not sent again"))
    }

    /** The field test of 2026-12-21: answered questions were also queued for the PC. */
    @Test
    fun a_question_this_phone_answered_is_not_kept_for_the_pc() {
        val source = java.io.File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val send = source.substring(source.indexOf("private suspend fun sendTypedChatNow("))
        val answered = send.indexOf("phoneFallbackAnswer(message, picture")
        val kept = send.indexOf("val kept = keep()")
        assertTrue("the phone's own answer is tried first", answered in 0 until kept)
        val labelled = send.substring(answered, kept)
        assertFalse("an answered question is never also kept", labelled.contains("keep()"))
    }

    /** 2026-12-22: a temporary chat's message was kept, then sent later as an ordinary one. */
    @Test
    fun a_temporary_chat_is_never_held_for_the_pc() {
        val source = java.io.File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val keep = source.substring(source.indexOf("private fun keepForPc("))
        val refused = keep.indexOf("if (temporary) return null")
        assertTrue("refused before anything is stored", refused in 0 until keep.indexOf("pcWait.add("))
        val send = source.substring(source.indexOf("private suspend fun sendTypedChatNow("))
        assertTrue("read at Send", send.indexOf("val temporary = chat.temporary.value") in 0 until
            send.indexOf("chat.send("))
    }
}
