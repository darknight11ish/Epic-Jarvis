package com.jarvis.client.offline

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** The chats this phone keeps and the search over them ([PhoneChats]). */
class PhoneChatsTest {

    @get:Rule
    val folder = TemporaryFolder()

    /** A stand-in for the Keystore: reversible, and visibly not the plain words. */
    private class Flip(var fails: Boolean = false, var busy: Boolean = false) : PhoneChats.Seal {
        override fun seal(plain: String): String = "sealed:" + plain.reversed()
        override fun open(blob: String): String? {
            check(!busy) { "the key store is busy" }
            return if (fails || !blob.startsWith("sealed:")) null else blob.removePrefix("sealed:").reversed()
        }
    }

    private fun chats(seal: Flip = Flip(), max: Int = 500, file: File = File(folder.root, "c.bin")) =
        PhoneChats(file, seal, max)

    @Test
    fun `a chat is kept newest first and never in plain words`() {
        val c = chats()
        assertTrue(c.add("what is a meeting", "a time people meet", 1_000))
        assertTrue(c.add("and a minute", "sixty seconds", 2_000))
        assertEquals(listOf("and a minute", "what is a meeting"), c.all().map { it.question })
        assertFalse(File(folder.root, "c.bin").readText().contains("meeting"))
    }

    @Test
    fun `the oldest goes when the list is full`() {
        val c = chats(max = 2)
        c.add("one", "1a", 1); c.add("two", "2a", 2); c.add("three", "3a", 3)
        assertEquals(listOf("three", "two"), c.all().map { it.question })
    }

    @Test
    fun `one chat can be deleted and all can`() {
        val c = chats()
        c.add("one", "a", 5); c.add("two", "b", 5)
        val ids = c.all().map { it.id }
        assertEquals("ids differ even in the same millisecond", 2, ids.toSet().size)
        assertTrue(c.delete(ids.first()))
        assertFalse(c.delete(ids.first()))
        assertEquals(1, c.all().size)
        c.clear()
        assertTrue(c.all().isEmpty())
    }

    @Test
    fun `a file that will not open is set aside, never written over`() {
        val seal = Flip()
        val c = chats(seal)
        c.add("one", "a", 1)
        seal.fails = true
        assertTrue(c.all().isEmpty())
        assertTrue(File(folder.root, "c.bin.unreadable").isFile)
    }

    @Test
    fun `a file that cannot be opened just now is left alone`() {
        val seal = Flip()
        val c = chats(seal)
        c.add("one", "a", 1)
        seal.busy = true
        assertTrue(c.all().isEmpty())
        assertFalse(c.add("two", "b", 2))
        seal.busy = false
        assertEquals(listOf("one"), c.all().map { it.question })
        assertFalse(File(folder.root, "c.bin.unreadable").exists())
    }

    @Test
    fun `secrets are hidden before anything is written`() {
        assertEquals("my password is [hidden]", PhoneChats.hide("my password is hunter2"))
        assertEquals("pin: [hidden]", PhoneChats.hide("pin: 4821"))
        assertEquals("card [hidden] please", PhoneChats.hide("card 4111 1111 1111 1111 please"))
        assertTrue("an everyday password question stays", PhoneChats.hide("what is a good password manager").contains("manager"))
    }

    @Test
    fun `search finds chats and notes, best first`() {
        val c = chats()
        c.add("when is the dentist", "you did not say", 1_000)
        c.add("what goes in bread", "flour, water, yeast and salt", 2_000)
        val notes = listOf(PhoneNotes.Note("dentist called about Tuesday", 3_000))
        val hits = PhoneChats.search("dentist", c.all(), notes)
        assertEquals(2, hits.size)
        assertTrue(hits.first().note)
        assertEquals(1, PhoneChats.search("bread flour", c.all(), notes).size)
        assertTrue("both words are needed", PhoneChats.search("bread dentist", c.all(), notes).isEmpty())
        assertTrue(PhoneChats.search("a", c.all(), notes).isEmpty())
    }

    @Test
    fun `the sentences typed about saved chats`() {
        assertEquals(PhoneChatsCommand.Ask.Keep(false), PhoneChatsCommand.command("Stop keeping chats on this phone."))
        assertEquals(PhoneChatsCommand.Ask.Keep(true), PhoneChatsCommand.command("keep my phone chats"))
        assertEquals(PhoneChatsCommand.Ask.Clear, PhoneChatsCommand.command("delete my phone chats"))
        assertEquals(PhoneChatsCommand.Ask.Search("the dentist", true), PhoneChatsCommand.command("search my phone chats for the dentist"))
        assertEquals(PhoneChatsCommand.Ask.Search("bread", false), PhoneChatsCommand.command("search my chats for bread"))
        assertNull(PhoneChatsCommand.command("what is a chat"))
        assertNull(PhoneChatsCommand.command("search the web for bread"))
    }

    @Test
    fun `a search in chat shows the best few and says there are more`() {
        val hits = (1..7).map { PhoneChats.Hit(false, it.toLong(), "q$it", "a$it", it.toLong()) }
        val said = PhoneChatsWords.found(hits) { "Dec $it" }
        assertTrue(said.contains("- Dec 1: q1 - a1"))
        assertTrue(said.contains("And 2 more"))
        assertEquals(PhoneChatsWords.NOTHING_FOUND, PhoneChatsWords.found(emptyList()) { "" })
    }
}
