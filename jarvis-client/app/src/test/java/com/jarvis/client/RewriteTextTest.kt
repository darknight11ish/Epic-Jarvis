package com.jarvis.client

import com.jarvis.client.net.RewriteText
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * "Rewrite with Atlas" (2026-12-12): the selected words are held, never sent by
 * themselves, and never replace what the owner was already typing.
 */
class RewriteTextTest {

    @Test
    fun empty_selections_hold_nothing() {
        assertNull(RewriteText.take(null))
        assertNull(RewriteText.take("   \n "))
        assertEquals("hi there", RewriteText.take("  hi there \n"))
    }

    @Test
    fun a_huge_selection_is_cut() {
        val held = RewriteText.take("a".repeat(RewriteText.MAX_CHARS + 500))!!
        assertEquals(RewriteText.MAX_CHARS, held.length)
    }

    @Test
    fun the_owner_s_own_words_are_never_replaced() {
        assertEquals(RewriteText.ASK, RewriteText.draftFor(""))
        assertEquals("make it shorter", RewriteText.draftFor("make it shorter"))
    }

    @Test
    fun the_constants_are_android_s_own() {
        assertEquals("android.intent.action.PROCESS_TEXT", RewriteText.ACTION)
        assertEquals("android.intent.extra.PROCESS_TEXT", RewriteText.EXTRA)
    }

    @Test
    fun the_menu_entry_holds_the_words_and_sends_nothing_itself() {
        val root = generateSequence(File("").absoluteFile) { it.parentFile }
            .first { File(it, "app/src/main").isDirectory }
        val manifest = File(root, "app/src/main/AndroidManifest.xml").readText()
        assertTrue(manifest.contains("android:name=\".RewriteWithAtlas\""))
        assertTrue(manifest.contains("android.intent.action.PROCESS_TEXT"))
        val main = File(root, "app/src/main/java/com/jarvis/client/MainActivity.kt").readText()
        val block = main.substringAfter("RewriteText.ACTION").substringBefore("return")
        assertTrue("the selected words go to the Shared text chip", block.contains("processText.value"))
        assertTrue("nothing is sent from the menu entry", !block.contains("sendTypedChat"))
    }
}
