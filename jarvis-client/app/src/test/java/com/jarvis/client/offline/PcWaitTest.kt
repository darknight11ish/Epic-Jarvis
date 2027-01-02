package com.jarvis.client.offline

import com.jarvis.client.localai.LocalAiFlagStore
import com.jarvis.client.net.FollowUpQueue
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

    @Test fun a_queued_message_is_saved_only_when_the_pc_is_out_of_reach() {
        fun saves(
            linkUp: Boolean = false, keepOn: Boolean = true, incognito: Boolean = false,
            phoneOnly: Boolean = false, spoken: Boolean = false, provenance: String = Provenance.TYPED,
        ) = PcWaitRules.savesQueued(linkUp, keepOn, incognito, phoneOnly, spoken, provenance)
        assertTrue(saves())
        assertFalse(saves(linkUp = true))
        assertFalse(saves(keepOn = false))
        assertFalse(saves(incognito = true))
        assertFalse(saves(phoneOnly = true))
        assertFalse(saves(spoken = true))
        assertFalse(saves(provenance = Provenance.SHARED))
    }

    @Test fun a_taken_over_message_survives_the_app_closing() {
        val store = MemStore()
        val queue = FollowUpQueue()
        queue.add("first", Provenance.TYPED)
        queue.add("second", Provenance.TYPED)
        assertEquals(2, list(store).takeOver(queue) { true })
        assertTrue(queue.state.value.items.isEmpty())
        assertEquals(listOf("first", "second"), list(store).state.value.items.map { it.text })
    }

    @Test fun a_full_list_leaves_the_rest_queued() {
        val l = list()
        repeat(PcWaitList.MAX_ITEMS - 1) { l.add("m$it", Provenance.TYPED) }
        val queue = FollowUpQueue()
        queue.add("fits", Provenance.TYPED)
        queue.add("does not", Provenance.TYPED)
        assertEquals(1, l.takeOver(queue) { true })
        assertEquals(listOf("does not"), queue.state.value.items.map { it.text })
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

    @Test fun a_failed_send_keeps_the_only_message_and_holds_it() {
        val store = MemStore()
        val l = list(store)
        l.add("call mum", Provenance.TYPED)
        val out = l.takeNextAuto(true)!!
        l.keepUnsent(out, PcWaitList.Hold.FAILED)
        assertEquals(listOf("call mum"), l.state.value.items.map { it.text })
        // The pause outlives a restart: nothing goes by itself.
        val again = list(store)
        assertEquals(PcWaitList.Hold.FAILED, again.state.value.hold)
        assertNull(again.takeNextAuto(true))
    }

    @Test fun a_message_mid_send_when_the_app_dies_comes_back_held() {
        val store = MemStore()
        val l = list(store)
        l.add("a", Provenance.TYPED)
        l.takeNextAuto(true)!!
        val again = list(store)
        assertEquals(listOf("a"), again.state.value.items.map { it.text })
        assertEquals(PcWaitList.Hold.UNSURE, again.state.value.hold)
    }

    @Test fun an_answered_message_is_gone_and_unpairing_mid_send_stays_cleared() {
        val store = MemStore()
        val l = list(store)
        l.add("a", Provenance.TYPED)
        l.sent(l.takeNextAuto(true)!!)
        assertTrue(list(store).state.value.items.isEmpty())
        l.add("b", Provenance.TYPED)
        val b = l.takeNextAuto(true)!!
        l.clear()
        l.keepUnsent(b, PcWaitList.Hold.UNSURE)
        assertTrue(l.state.value.items.isEmpty())
    }

    @Test fun another_address_never_gets_kept_words_by_itself() {
        val store = MemStore()
        val l = list(store)
        l.bind("old.nord")
        l.add("private", Provenance.TYPED)
        l.bind("OLD.nord:4719/")
        assertFalse(l.state.value.items[0].otherPc)
        l.bind("new.nord")
        l.add("fresh", Provenance.TYPED)
        assertEquals("fresh", l.takeNextAuto(true)!!.text)
        val again = list(store)
        again.bind("new.nord")
        val old = again.state.value.items.first { it.text == "private" }
        assertTrue(old.otherPc)
        assertEquals("private", again.takeById(old.id)!!.text)
    }
}
