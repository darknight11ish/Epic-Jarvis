package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.voice.UploadWords
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Field test 2026-12-12: a voice upload failed and the phone said "Could not
 * reach the desktop to hear that." although the PC was reachable. Each kind of
 * failure now has its own sentence, and only a real network failure blames the
 * network.
 */
class UploadWordsTest {

    @Test
    fun `only a network failure says the PC could not be reached`() {
        assertEquals(UploadWords.UNREACHABLE,
            UploadWords.forError(ApiError.Unreachable("timeout", "connect_timeout")))
        val notNetwork = listOf(
            ApiError.BadToken, ApiError.NotFound, ApiError.NotAvailable,
            ApiError.Server(500, "boom"), ApiError.Server(413, ""),
            ApiError.Malformed("not json"), ApiError.AlreadyHandled,
        )
        for (e in notNetwork) {
            assertFalse(e.toString(), UploadWords.forError(e).contains("Could not reach"))
        }
    }

    @Test
    fun `each failure says what to do next`() {
        assertEquals(UploadWords.REFUSED, UploadWords.forError(ApiError.BadToken))
        assertEquals(UploadWords.NO_VOICE, UploadWords.forError(ApiError.NotFound))
        assertEquals(UploadWords.NO_VOICE, UploadWords.forError(ApiError.NotAvailable))
        assertEquals(UploadWords.TOO_LONG, UploadWords.forError(ApiError.Server(413, "")))
        assertEquals(UploadWords.UNREADABLE, UploadWords.forError(ApiError.Malformed("x")))
        val server = UploadWords.forError(ApiError.Server(500, "{\"error\": \"secret detail\"}"))
        assertTrue(server, server.contains("(500)"))
        assertFalse("the PC's raw body is never shown", server.contains("secret detail"))
    }

    @Test
    fun `the sentences name Atlas and the PC, never Jarvis or the desktop`() {
        val all = listOf(UploadWords.UNREACHABLE, UploadWords.REFUSED, UploadWords.NO_VOICE,
            UploadWords.TOO_LONG, UploadWords.UNREADABLE, UploadWords.serverProblem(500))
        for (s in all) {
            assertFalse(s, s.contains("Jarvis"))
            assertFalse(s, s.contains("desktop"))
        }
    }
}
