package com.jarvis.client

import com.jarvis.client.net.WakePc
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Wake my PC" (2026-12-12): the address, the bytes, and the honest words. */
class WakePcTest {

    private val mac = byteArrayOf(0x3C, 0x7C, 0x3F, 0x12, 0x34, 0x56)

    @Test
    fun `every usual way of writing the address is read`() {
        for (raw in listOf("3C:7C:3F:12:34:56", "3c-7c-3f-12-34-56", "3C7C.3F12.3456", "3c7c3f123456", " 3C:7C:3F:12:34:56 ")) {
            assertArrayEquals(raw, mac, WakePc.parse(raw))
            assertEquals(raw, "3C:7C:3F:12:34:56", WakePc.tidy(raw))
        }
    }

    @Test
    fun `an address no network card has is refused`() {
        for (raw in listOf(null, "", "3C:7C:3F:12:34", "3C:7C:3F:12:34:5G", "00:00:00:00:00:00",
            "FF:FF:FF:FF:FF:FF", "01:00:5E:00:00:01", "3C:7C:3F:12:34:56:78")) {
            assertNull(raw.toString(), WakePc.parse(raw))
        }
    }

    @Test
    fun `the signal is six FF bytes then the address sixteen times`() {
        val p = WakePc.packet(mac)
        assertEquals(102, p.size)
        assertTrue((0 until 6).all { p[it] == 0xFF.toByte() })
        for (i in 0 until 16) assertArrayEquals(mac, p.copyOfRange(6 + i * 6, 12 + i * 6))
    }

    @Test
    fun `it is sent on both usual ports and never claims the PC woke`() {
        val seen = mutableListOf<Pair<Int, Int>>()
        val said = WakePc.send("3C:7C:3F:12:34:56") { bytes, port -> seen += bytes.size to port; true }
        assertEquals(listOf(102 to 9, 102 to 7), seen)
        assertEquals(WakePc.SENT, said)
        assertTrue(!said.contains("woke") && !said.contains("is awake"))
    }

    @Test
    fun `a bad address sends nothing, and a network that refuses says so`() {
        var calls = 0
        assertEquals(WakePc.BAD_ADDRESS, WakePc.send("hello") { _, _ -> calls++; true })
        assertEquals(0, calls)
        assertEquals(WakePc.NOT_SENT, WakePc.send("3C:7C:3F:12:34:56") { _, _ -> false })
    }
}
