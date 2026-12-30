package com.jarvis.client

import com.jarvis.client.data.SharedLook
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The face and colours both apps share: an old copy here never beats the PC (2026-12-30). */
class SharedLookTest {

    private fun source(path: String) = File("src/main/java/com/jarvis/client/$path").readText()

    @Test
    fun the_pc_wins_over_an_old_copy() {
        val old = SharedLook.Part("blue", unsent = false, seen = "blue")
        assertEquals(SharedLook.Part("green", false, "green"), SharedLook.read(old, "green"))
    }

    @Test
    fun an_unsent_change_stays_only_while_the_pc_has_not_moved() {
        val mine = SharedLook.Part("rose", unsent = true, seen = "blue")
        assertEquals(mine, SharedLook.read(mine, "blue"))
        assertEquals("green", SharedLook.read(mine, "green").value)
    }

    @Test
    fun sent_clears_the_mark_unless_it_changed_on_the_way() {
        val mine = SharedLook.Part("rose", unsent = true, seen = "blue")
        assertEquals(SharedLook.Part("rose", false, "rose"), SharedLook.sent(mine, "rose"))
        assertTrue(SharedLook.sent(mine.copy(value = "teal"), "rose").unsent)
    }

    @Test
    fun only_changes_made_here_are_sent_and_a_reconnect_reads_again() {
        val store = source("data/AppearanceStore.kt")
        assertTrue("if (unsent(SHARED_BINDINGS)) root.put(\"bindings\"" in store)
        assertTrue("unsent(SHARED_FACE)" in store && "unsent(SHARED_GALAXY)" in store)
        val runtime = source("JarvisRuntime.kt")
        val all = runtime.substringAfter("suspend fun refreshAll()").substringBefore("rereadAfterReconnect")
        assertTrue("runCatching { refreshAppearance() }" in all)
        assertTrue("appearance.markSent(doc)" in runtime)
        // Simple Home for a mode goes past setLook, which is the owner's hand.
        assertTrue("appearance.stepModeHome(modeActivation" in source("MainActivity.kt"))
    }
}
