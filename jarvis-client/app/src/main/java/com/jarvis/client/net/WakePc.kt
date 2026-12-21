package com.jarvis.client.net

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress

/**
 * "Wake my PC" from the phone (2026-12-12): the owner's "work while the PC
 * sleeps" gap. A sleeping PC cannot hear a chat message, but most network
 * cards can be told to wake the PC by a small "wake-up" signal sent on the
 * home network. That signal is only the card's own address repeated, so it
 * carries no words, no token and nothing about the owner.
 *
 * WHAT THIS DOES AND DOES NOT DO
 *  - It works only when the phone is on the SAME home Wi-Fi as the PC: the
 *    signal does not travel over Tailscale or Meshnet, and it is never sent to
 *    the internet. The phone still talks to Atlas itself only over those
 *    private networks; this signal is not a way of talking to Atlas.
 *  - The owner types the PC's network card address once (the PC tells them
 *    it: "what is my PC's wake address?"). It is kept on this phone only.
 *  - Sending is not proof: a PC set up wrongly simply stays asleep, so the
 *    words after a send never claim the PC woke.
 *
 * Pure apart from [send], which takes the sender as a parameter so
 * WakePcTest can prove the bytes without a network.
 */
object WakePc {

    const val HEADING = "Wake my PC"
    const val INTRO =
        "Wake a sleeping PC from this phone. It works only when this phone is on the same home Wi-Fi " +
            "as the PC. Ask Atlas \"what is my PC's wake address?\" while the PC is on, and type the " +
            "address it gives you here."
    const val FIELD_LABEL = "The PC's network card address"
    const val FIELD_HINT = "It looks like 3C:7C:3F:12:34:56"
    const val WAKE = "Wake my PC"
    const val SENT =
        "Sent. If the PC is set up for it, it wakes in about a minute. If it does not, ask Atlas " +
            "\"how do I set up waking my PC?\" the next time the PC is on."
    const val NOT_SENT = "Nothing was sent: this phone could not reach its Wi-Fi network. Check Wi-Fi is on."
    const val BAD_ADDRESS =
        "That does not look like a network card address. It is 12 letters and numbers (0 to 9, A to F), " +
            "often written in pairs like 3C:7C:3F:12:34:56."

    /** The two ports wake-up signals are usually sent to. Both are tried. */
    val PORTS = listOf(9, 7)

    /**
     * The address as six bytes, or null. Accepts pairs split by ":" or "-",
     * groups of four split by ".", or 12 characters in a row. An all-zero,
     * all-FF or group address (lowest bit of the first byte set) is refused:
     * no network card has one.
     */
    fun parse(raw: String?): ByteArray? {
        val hex = raw.orEmpty().trim().replace(":", "").replace("-", "").replace(".", "").replace(" ", "")
        if (hex.length != 12 || hex.any { it !in "0123456789abcdefABCDEF" }) return null
        val bytes = ByteArray(6) { i -> hex.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
        if (bytes.all { it == 0.toByte() } || bytes.all { it == 0xFF.toByte() }) return null
        if ((bytes[0].toInt() and 1) == 1) return null
        return bytes
    }

    /** The address written the one way the screen shows it: 3C:7C:3F:12:34:56. */
    fun tidy(raw: String?): String? =
        parse(raw)?.joinToString(":") { "%02X".format(it.toInt() and 0xFF) }

    /** The wake-up signal: six 0xFF bytes, then the address sixteen times (102 bytes). */
    fun packet(address: ByteArray): ByteArray {
        require(address.size == 6)
        val out = ByteArray(6 + 16 * 6) { 0xFF.toByte() }
        for (i in 0 until 16) address.copyInto(out, 6 + i * 6)
        return out
    }

    /** Sends one signal: (bytes, port) -> sent. */
    fun interface Sender {
        fun send(bytes: ByteArray, port: Int): Boolean
    }

    /** The real sender: this home network only (the "everyone on this network" address). */
    val homeNetwork = Sender { bytes, port ->
        runCatching {
            DatagramSocket().use { s ->
                s.broadcast = true
                s.send(DatagramPacket(bytes, bytes.size, InetAddress.getByName("255.255.255.255"), port))
            }
            true
        }.getOrDefault(false)
    }

    /**
     * Sends the signal for [raw] on every port in [PORTS], and returns the one
     * sentence to show. Call it off the main thread.
     */
    fun send(raw: String?, sender: Sender = homeNetwork): String {
        val address = parse(raw) ?: return BAD_ADDRESS
        val bytes = packet(address)
        var any = false
        for (port in PORTS) {
            if (sender.send(bytes, port)) any = true
        }
        return if (any) SENT else NOT_SENT
    }
}
