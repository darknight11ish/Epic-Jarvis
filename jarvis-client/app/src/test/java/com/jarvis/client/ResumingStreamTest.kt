package com.jarvis.client

import com.jarvis.client.modeldl.ResumingStream
import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class ResumingStreamTest {

    private val whole = ByteArray(1_000) { (it % 251).toByte() }

    /** Sends [bytes], then drops the connection instead of ending. */
    private fun dropsAfter(bytes: ByteArray): InputStream = object : InputStream() {
        private val inner = ByteArrayInputStream(bytes)
        override fun read(): Int = inner.read().takeIf { it >= 0 } ?: throw IOException("dropped")
        override fun read(b: ByteArray, off: Int, len: Int): Int =
            inner.read(b, off, len).takeIf { it >= 0 } ?: throw IOException("dropped")
    }

    @Test
    fun `a dropped download carries on from where it was`() {
        val asked = mutableListOf<Long>()
        var waits = 0
        val stream = ResumingStream(
            first = dropsAfter(whole.copyOfRange(0, 400)),
            total = whole.size.toLong(),
            reopen = { from ->
                asked += from
                if (asked.size == 1) throw IOException("still no network")
                ByteArrayInputStream(whole.copyOfRange(from.toInt(), whole.size))
            },
            mayRetry = { true },
            pause = { waits++ },
        )
        assertArrayEquals(whole, stream.readBytes())
        assertEquals(listOf(400L, 400L), asked)
        assertEquals(2, waits)
    }

    @Test
    fun `a body that ends early is treated as a drop`() {
        val stream = ResumingStream(
            first = ByteArrayInputStream(whole.copyOfRange(0, 10)),
            total = whole.size.toLong(),
            reopen = { from -> ByteArrayInputStream(whole.copyOfRange(from.toInt(), whole.size)) },
            mayRetry = { true },
            pause = {},
        )
        assertArrayEquals(whole, stream.readBytes())
    }

    @Test
    fun `it gives up when the site cannot send the rest, or after enough tries`() {
        val cannot = ResumingStream(dropsAfter(ByteArray(5)), 100L, { null }, { true }, {})
        assertThrows(IOException::class.java) { cannot.readBytes() }
        var tries = 0
        val never = ResumingStream(
            dropsAfter(ByteArray(5)), 100L,
            { throw IOException("no network") }, { true }, { tries++ }, maxTries = 3,
        )
        assertThrows(IOException::class.java) { never.readBytes() }
        assertEquals(3, tries)
    }

    @Test
    fun `only the rest of the file is accepted`() {
        assertEquals(true, ResumingStream.startsAt("bytes 400-999/1000", 400L))
        assertEquals(false, ResumingStream.startsAt("bytes 0-999/1000", 400L))
        assertEquals(false, ResumingStream.startsAt(null, 400L))
    }
}
