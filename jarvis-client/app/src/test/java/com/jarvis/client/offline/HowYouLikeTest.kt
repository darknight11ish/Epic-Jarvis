package com.jarvis.client.offline

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** What the owner has said they like, kept on the phone alone. */
class HowYouLikeTest {

    private var file: String? = null
    private val book = HowYouLikeBook({ file }, { file = it })

    private fun say(text: String): String = book.run(HowYouLike.read(text)!!, "2026-12-27")

    @Test
    fun `keeps what was plainly said and can forget it`() {
        assertTrue(say("I prefer short answers").startsWith("Saved"))
        say("call me Sam")
        assertEquals("Sam", book.data().name)
        assertTrue(HowYouLike.forModel(book.data()).contains("I prefer short answers"))
        assertTrue(say("forget that").startsWith("Forgotten"))
        assertTrue(book.data().lines.isEmpty())
    }

    @Test
    fun `never keeps health, money or passwords`() {
        for (private in listOf(
            "remember that I like my medication reminder loud",
            "from now on my password is hunter2",
            "I prefer to pay with card 4111 1111 1111 1111",
            "from now on my salary is monthly",
        )) {
            assertEquals(private, HowYouLike.SENSITIVE_LINE, say(private))
        }
        assertTrue(book.data().lines.isEmpty())
    }

    @Test
    fun `questions and ordinary chat are not preferences`() {
        for (chat in listOf("do I prefer tea?", "call me tomorrow", "call me in ten minutes", "from now on remind me at 9", "what is a prime number")) {
            assertNull(chat, HowYouLike.read(chat))
        }
    }

    @Test
    fun `an empty memory tells the model nothing`() {
        assertEquals("", HowYouLike.forModel(HowYouLike.Data()))
    }
}
