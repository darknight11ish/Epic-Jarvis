package com.jarvis.client.watch

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.net.InetAddress

// APPLE-WATCH-BRIDGE
class ReceiverTest {

    private var clock = 1_000_000L
    private var password = "abcde-fghjk-mnpqr-stuvw"
    private val saved = mutableListOf<String>()
    private val receiver = Receiver(
        password = { password },
        limit = WrongPasswordLimit { clock },
        save = { saved += it; Saved.Ok(1) },
        nowMs = { clock },
    )

    private fun ip(text: String) = InetAddress.getByName(text)

    private fun send(
        request: String,
        from: String = "192.168.1.20",
    ): String {
        val out = ByteArrayOutputStream()
        receiver.serve(ip(from), ByteArrayInputStream(request.toByteArray()), out)
        return out.toString()
    }

    private fun post(auth: String?, body: String = "{}", extra: String = "") =
        "POST /telemetry HTTP/1.1\r\nContent-Length: ${body.length}\r\n" +
            (auth?.let { "Authorization: Bearer $it\r\n" } ?: "") + extra + "\r\n" + body

    @Test
    fun `the right password is saved, with no CORS headers`() {
        val reply = send(post(password, """{"a":1}"""))
        assertTrue(reply, reply.startsWith("HTTP/1.1 200"))
        assertEquals(listOf("""{"a":1}"""), saved)
        assertFalse(reply.lowercase().contains("access-control"))
    }

    @Test
    fun `no password, a wrong one, or none configured saves nothing`() {
        assertTrue(send(post(null)).startsWith("HTTP/1.1 401"))
        assertTrue(send(post("nope")).startsWith("HTTP/1.1 401"))
        password = ""
        assertTrue(send(post("")).startsWith("HTTP/1.1 401"))
        assertTrue(saved.isEmpty())
    }

    @Test
    fun `five wrong passwords shut that address out, even with the right one, for ten minutes`() {
        repeat(5) { send(post("nope")) }
        assertTrue(send(post(password)).startsWith("HTTP/1.1 429"))
        assertTrue(send(post(password), from = "192.168.1.21").startsWith("HTTP/1.1 200"))
        clock += WrongPasswordLimit.WINDOW_MS
        assertTrue(send(post(password)).startsWith("HTTP/1.1 200"))
    }

    @Test
    fun `a browser's preflight gets no permission`() {
        val reply = send("OPTIONS /telemetry HTTP/1.1\r\nOrigin: http://example.com\r\n\r\n")
        assertTrue(reply.startsWith("HTTP/1.1 405"))
        assertFalse(reply.lowercase().contains("access-control"))
    }

    @Test
    fun `too big, wrong path or cut short is refused`() {
        val big = "POST /telemetry HTTP/1.1\r\nAuthorization: Bearer $password\r\n" +
            "Content-Length: ${Receiver.MAX_BODY_BYTES + 1}\r\n\r\n"
        assertTrue(send(big).startsWith("HTTP/1.1 413"))
        assertTrue(send("POST /other HTTP/1.1\r\n\r\n").startsWith("HTTP/1.1 404"))
        val short = "POST /telemetry HTTP/1.1\r\nAuthorization: Bearer $password\r\nContent-Length: 50\r\n\r\n{}"
        assertTrue(send(short).startsWith("HTTP/1.1 400"))
        val longHead = "POST /telemetry HTTP/1.1\r\nX: " + "a".repeat(Receiver.MAX_HEAD_BYTES) + "\r\n\r\n"
        assertTrue(send(longHead).startsWith("HTTP/1.1 400"))
        assertTrue(saved.isEmpty())
    }

    @Test
    fun `only private and mesh addresses are answered`() {
        for (ok in listOf("127.0.0.1", "10.1.2.3", "172.16.0.9", "192.168.0.2", "100.64.0.1", "100.127.255.254", "fd7a:115c:a1e0::1")) {
            assertTrue(ok, Receiver.allowedPeer(ip(ok)))
        }
        for (no in listOf("8.8.8.8", "100.63.0.1", "100.128.0.1", "172.32.0.1", "2001:4860:4860::8888")) {
            assertFalse(no, Receiver.allowedPeer(ip(no)))
        }
        assertEquals("", send(post(password), from = "8.8.8.8"))
    }

    @Test
    fun `a made password is long and different every time`() {
        val a = ReceiverPassword.generate()
        assertEquals(23, a.length)
        assertTrue(a != ReceiverPassword.generate())
    }
}
