package com.jarvis.client.update

import java.io.File
import java.io.IOException
import java.nio.file.Files
import okhttp3.MediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody
import okio.Buffer
import okio.BufferedSource
import okio.ForwardingSource
import okio.buffer
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** A dropped connection carries on where it stopped (update/ResumingDownload.kt). No network. */
class ResumingDownloadTest {

    private val whole = ByteArray(300_000) { (it % 251).toByte() }
    private val sha = "a".repeat(64)

    /** What one try gets: status, the bytes served, Content-Range, and whether the line drops after them. */
    private data class Reply(val code: Int, val bytes: ByteArray, val range: String? = null, val drop: Boolean = false)

    private class Run(val out: ResumingDownload.Out, val asked: List<String?>, val dir: File)

    private fun run(vararg replies: Reply, dir: File = Files.createTempDirectory("res").toFile()): Run {
        val asked = mutableListOf<String?>()
        val queue = replies.toMutableList()
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            asked += chain.request().header("Range")
            // Nothing left to answer with: the line is down.
            val r = queue.removeFirstOrNull() ?: throw IOException("down")
            Response.Builder()
                .request(chain.request())
                .protocol(Protocol.HTTP_1_1)
                .code(r.code)
                .message("x")
                .apply { r.range?.let { header("Content-Range", it) } }
                .body(body(r))
                .build()
        }.build()
        val out = ResumingDownload.fetch(
            client, "https://github.com/x", dir, "app.apk", sha, whole.size.toLong(), 1_000_000L,
            hostOk = { true }, progress = { _, _ -> }, pause = {},
        )
        return Run(out, asked, dir)
    }

    private fun body(r: Reply): ResponseBody = object : ResponseBody() {
        override fun contentType(): MediaType? = null
        override fun contentLength(): Long = -1
        override fun source(): BufferedSource = object : ForwardingSource(Buffer().write(r.bytes)) {
            override fun read(sink: Buffer, byteCount: Long): Long {
                val n = super.read(sink, byteCount)
                if (n == -1L && r.drop) throw IOException("lost")
                return n
            }
        }.buffer()
    }

    private fun rest(from: Int) = Reply(206, whole.copyOfRange(from, whole.size), "bytes $from-${whole.size - 1}/${whole.size}")

    private fun done(run: Run): ByteArray = (run.out as ResumingDownload.Out.Done).file.readBytes()

    @Test
    fun `a dropped connection resumes from what arrived`() {
        val r = run(Reply(200, whole.copyOf(100_000), drop = true), rest(100_000))
        assertArrayEquals(whole, done(r))
        assertEquals(listOf(null, "bytes=100000-"), r.asked)
    }

    @Test
    fun `a server that sends the whole file again starts again, not glued on`() {
        val r = run(Reply(200, whole.copyOf(100_000), drop = true), Reply(200, whole))
        assertArrayEquals(whole, done(r))
    }

    @Test
    fun `a range that does not continue the file is not appended`() {
        val wrong = Reply(206, whole.copyOfRange(0, 50_000), "bytes 0-49999/${whole.size}")
        val r = run(Reply(200, whole.copyOf(100_000), drop = true), wrong, Reply(200, whole))
        assertArrayEquals(whole, done(r))
        assertEquals(listOf(null, "bytes=100000-", null), r.asked)
    }

    @Test
    fun `it gives up after tries that gain nothing, keeping what arrived for next time`() {
        val first = run(Reply(200, whole.copyOf(100_000), drop = true))
        assertEquals(ResumingDownload.LOST, (first.out as ResumingDownload.Out.No).why)
        assertEquals(1 + ResumingDownload.STUCK_TRIES, first.asked.size)
        val again = run(rest(100_000), dir = first.dir)
        assertArrayEquals(whole, done(again))
    }

    @Test
    fun `another build's half file is thrown away`() {
        val dir = Files.createTempDirectory("res").toFile()
        val old = File(dir, ResumingDownload.partName("b".repeat(64))).apply { writeBytes(ByteArray(10)) }
        val r = run(Reply(200, whole), dir = dir)
        assertArrayEquals(whole, done(r))
        assertFalse(old.exists())
        assertEquals(listOf<String?>(null), r.asked)
    }

    @Test
    fun `a missing file is said at once`() {
        val r = run(Reply(404, ByteArray(0)))
        assertTrue((r.out as ResumingDownload.Out.No).why.contains("HTTP 404"))
        assertEquals(1, r.asked.size)
    }
}
