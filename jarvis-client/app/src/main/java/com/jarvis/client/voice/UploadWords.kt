package com.jarvis.client.voice

import com.jarvis.client.net.ApiError

/**
 * What the phone says when a spoken clip did not get through to the PC.
 *
 * Until the field test of 2026-12-12 every failure said "Could not reach the
 * desktop to hear that." - even when the PC was reachable and had answered
 * with an error of its own. That sent the owner to check the network when the
 * network was fine. Now each kind of failure says what really happened, and
 * what to do next. Pure Kotlin, so the JVM test holds every sentence.
 */
object UploadWords {

    const val UNREACHABLE =
        "Could not reach your PC to hear that. Check that the PC is on and this phone is " +
            "connected to it, then try again."
    const val REFUSED =
        "Your PC turned this phone away, so it could not hear that. Pair the phone again, " +
            "then try again."
    const val NO_VOICE =
        "Your PC's Atlas cannot take spoken questions right now: voice is off or not set up there."
    const val TOO_LONG =
        "That recording was too long for your PC to take. Try a shorter question."
    const val UNREADABLE =
        "Your PC answered, but the answer could not be read. Try again."

    /** "Your PC hit a problem (500) ..." - the PC was reached; the network is fine. */
    fun serverProblem(code: Int): String =
        "Your PC got the recording but hit a problem ($code) while hearing it. Nothing was " +
            "saved. Try again."

    fun forError(error: ApiError): String = when (error) {
        is ApiError.Unreachable -> UNREACHABLE
        ApiError.BadToken -> REFUSED
        ApiError.NotFound, ApiError.NotAvailable -> NO_VOICE
        is ApiError.Server -> if (error.code == 413) TOO_LONG else serverProblem(error.code)
        ApiError.AlreadyHandled -> serverProblem(409)
        is ApiError.Malformed -> UNREADABLE
    }
}
