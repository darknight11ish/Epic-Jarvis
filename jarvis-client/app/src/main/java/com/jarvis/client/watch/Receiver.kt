// APPLE-WATCH-BRIDGE (docs/APPLE-WATCH-BRIDGE.md). Delete this folder to remove it.
package com.jarvis.client.watch

import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.io.OutputStream
import java.net.Inet4Address
import java.net.Inet6Address
import java.net.InetAddress
import java.security.SecureRandom

/** What saving an upload came to. */
sealed interface Saved {
    data class Ok(val count: Int) : Saved
    /** The body was not a Health Auto Export upload. */
    object NotAnExport : Saved
    /** Could not be saved right now; the sender should try again. */
    data class Failed(val why: String) : Saved
}

/** The password typed into Health Auto Export: long, random, easy to type. */
object ReceiverPassword {
    private const val ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"

    fun generate(random: SecureRandom = SecureRandom()): String =
        (1..4).joinToString("-") { (1..5).map { ALPHABET[random.nextInt(ALPHABET.length)] }.joinToString("") }
}

/** Five wrong passwords from one address in ten minutes shuts that address out for ten minutes. */
class WrongPasswordLimit(private val now: () -> Long) {
    private val failures = HashMap<String, ArrayDeque<Long>>()

    @Synchronized
    fun blocked(peer: String): Boolean {
        val list = failures[peer] ?: return false
        while (list.isNotEmpty() && now() - list.first() >= WINDOW_MS) list.removeFirst()
        return list.size >= MAX_FAILURES
    }

    @Synchronized
    fun failed(peer: String) {
        if (failures.size >= MAX_PEERS && peer !in failures) failures.clear()
        val list = failures.getOrPut(peer) { ArrayDeque() }
        list.addLast(now())
        while (list.size > MAX_FAILURES) list.removeFirst()
    }

    companion object {
        const val MAX_FAILURES = 5
        const val WINDOW_MS = 10 * 60_000L
        private const val MAX_PEERS = 500
    }
}

/**
 * The whole of the receiver's HTTP: one `POST /telemetry` with a password, and
 * nothing else. Plain streams, so the JVM tests drive it with bytes.
 *
 * On purpose: no CORS headers at all (a web page in a browser can never be given
 * permission to post here), no cookies, one request a connection.
 */
class Receiver(
    private val password: () -> String,
    private val limit: WrongPasswordLimit,
    private val save: (String) -> Saved,
    private val nowMs: () -> Long = System::currentTimeMillis,
) {
    fun serve(peer: InetAddress, input: InputStream, output: OutputStream) {
        if (!allowedPeer(peer)) return
        val deadline = nowMs() + REQUEST_DEADLINE_MS
        val head = readHead(input, deadline) ?: return reply(output, 400, "Bad request")
        val lines = head.split("\r\n")
        val parts = lines.first().split(" ")
        if (parts.size < 3) return reply(output, 400, "Bad request")
        val headers = lines.drop(1).mapNotNull { line ->
            val colon = line.indexOf(':')
            if (colon <= 0) null else line.substring(0, colon).trim().lowercase() to line.substring(colon + 1).trim()
        }.toMap()
        if (parts[0] != "POST") return reply(output, 405, "Only POST")
        if (parts[1].substringBefore('?').trimEnd('/') != PATH) return reply(output, 404, "Not here")

        val who = peer.hostAddress.orEmpty()
        if (limit.blocked(who)) return reply(output, 429, "Too many wrong passwords. Wait ten minutes.")
        val given = headers["x-atlas-password"]
            ?: headers["authorization"]?.let { if (it.startsWith("Bearer ", ignoreCase = true)) it.substring(7) else it }
        if (!BridgePolicy.tokenAccepted(password(), given)) {
            limit.failed(who)
            return reply(output, 401, "Wrong or missing password")
        }

        if (headers.containsKey("transfer-encoding")) return reply(output, 411, "Send a Content-Length")
        val length = headers["content-length"]?.toLongOrNull()
        if (length == null || length < 0) return reply(output, 411, "Send a Content-Length")
        if (length > MAX_BODY_BYTES) {
            return reply(output, 413, "Too big. Turn on Batch Requests, or send a shorter period.")
        }
        if (headers["expect"].equals("100-continue", ignoreCase = true)) {
            output.write("HTTP/1.1 100 Continue\r\n\r\n".toByteArray())
            output.flush()
        }
        val body = readBody(input, length.toInt(), deadline) ?: return reply(output, 400, "Upload cut short")
        when (val saved = save(String(body, Charsets.UTF_8))) {
            is Saved.Ok -> reply(output, 200, "Saved ${saved.count}")
            Saved.NotAnExport -> reply(output, 400, "Not a Health Auto Export JSON upload")
            is Saved.Failed -> reply(output, 503, saved.why)
        }
    }

    private fun readHead(input: InputStream, deadline: Long): String? {
        val buffer = ByteArrayOutputStream()
        var matched = 0
        val end = "\r\n\r\n"
        while (buffer.size() < MAX_HEAD_BYTES) {
            if (nowMs() > deadline) return null
            val b = input.read()
            if (b < 0) return null
            buffer.write(b)
            matched = if (b == end[matched].code) matched + 1 else if (b == '\r'.code) 1 else 0
            if (matched == end.length) return String(buffer.toByteArray(), Charsets.ISO_8859_1).dropLast(end.length)
        }
        return null
    }

    private fun readBody(input: InputStream, length: Int, deadline: Long): ByteArray? {
        val out = ByteArrayOutputStream(minOf(length, 64 * 1024))
        val chunk = ByteArray(16 * 1024)
        var left = length
        while (left > 0) {
            if (nowMs() > deadline) return null
            val n = input.read(chunk, 0, minOf(chunk.size, left))
            if (n < 0) return null
            out.write(chunk, 0, n)
            left -= n
        }
        return out.toByteArray()
    }

    private fun reply(output: OutputStream, status: Int, words: String) {
        val body = words.toByteArray(Charsets.UTF_8)
        val head = "HTTP/1.1 $status ${if (status == 200) "OK" else "Error"}\r\n" +
            "Content-Type: text/plain; charset=utf-8\r\nContent-Length: ${body.size}\r\nConnection: close\r\n\r\n"
        output.write(head.toByteArray(Charsets.ISO_8859_1))
        output.write(body)
        output.flush()
    }

    companion object {
        const val PORT = 8484
        const val PATH = "/telemetry"
        const val MAX_HEAD_BYTES = 8 * 1024
        const val MAX_BODY_BYTES = 8L * 1024 * 1024
        const val REQUEST_DEADLINE_MS = 60_000L

        /**
         * The phone's own private networks only: this phone, home Wi-Fi ranges,
         * and 100.64.0.0/10, which Meshnet and Tailscale hand out. Some mobile
         * carriers use that last range too, which is why the password is never
         * optional.
         */
        fun allowedPeer(address: InetAddress): Boolean {
            if (address.isLoopbackAddress || address.isLinkLocalAddress) return true
            val b = address.address
            if (address is Inet4Address) {
                return address.isSiteLocalAddress || isMesh(address)
            }
            // IPv6: fc00::/7, the private range (Tailscale's and Meshnet's too).
            return address is Inet6Address && (b[0].toInt() and 0xFE) == 0xFC
        }

        /** 100.64.0.0/10. */
        fun isMesh(address: InetAddress): Boolean {
            val b = address.address
            return address is Inet4Address && (b[0].toInt() and 0xFF) == 100 && (b[1].toInt() and 0xC0) == 64
        }
    }
}
