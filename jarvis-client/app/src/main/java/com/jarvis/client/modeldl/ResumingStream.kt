package com.jarvis.client.modeldl

import java.io.IOException
import java.io.InputStream

/**
 * A download that picks up where it stopped when the connection drops (the
 * owner's "All of the above with flexibility on any of them", 2026-12-26).
 *
 * It sits UNDER the fingerprint check, so the bytes are checked exactly as
 * before. It lasts only as long as the app is running: if Android closes
 * Atlas, the download starts over.
 *
 * [reopen] asks the site for the rest from [count] on. It returns null when the
 * site cannot send just the rest (then the download fails, as it used to), and
 * throws while there is still no connection (then it waits and tries again).
 */
class ResumingStream(
    first: InputStream,
    private val total: Long?,
    private val reopen: (from: Long) -> InputStream?,
    private val mayRetry: () -> Boolean,
    private val pause: (tries: Int) -> Unit,
    private val maxTries: Int = MAX_TRIES,
) : InputStream() {

    private var current: InputStream? = first
    private var tries = 0

    /** Bytes handed on so far. */
    var count = 0L
        private set

    private class CannotResume : IOException("the site cannot send the rest")

    override fun read(): Int {
        val one = ByteArray(1)
        val got = read(one, 0, 1)
        return if (got < 0) -1 else one[0].toInt() and 0xff
    }

    override fun read(b: ByteArray, off: Int, len: Int): Int {
        while (true) {
            try {
                val stream = current ?: (reopen(count) ?: throw CannotResume()).also { current = it }
                val got = stream.read(b, off, len)
                // A body that just ends before the size the site gave was cut off.
                if (got < 0 && total != null && count < total) throw IOException("ended early")
                if (got > 0) {
                    count += got
                    tries = 0
                }
                return got
            } catch (stop: CannotResume) {
                throw stop
            } catch (broken: IOException) {
                if (tries >= maxTries || !mayRetry()) throw broken
                tries++
                runCatching { current?.close() }
                current = null
                pause(tries)
                if (!mayRetry()) throw broken
            }
        }
    }

    override fun close() {
        current?.close()
        current = null
    }

    companion object {
        const val MAX_TRIES = 10

        /** 2, 4, 8, 16, then 30 seconds: about four minutes of no connection in all. */
        fun waitMs(tries: Int): Long = minOf(30_000L, 1_000L shl tries.coerceIn(1, 5))

        /** Does a `Content-Range` header ("bytes 100-199/200") start at [from]? */
        fun startsAt(contentRange: String?, from: Long): Boolean =
            contentRange?.trim()?.startsWith("bytes $from-") == true
    }
}
