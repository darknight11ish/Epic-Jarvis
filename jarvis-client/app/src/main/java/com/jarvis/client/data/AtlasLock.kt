package com.jarvis.client.data

import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec

/**
 * Atlas's own PIN or pattern (the owner, 2026-12-26: a lock for Atlas that
 * "can even be different" from the phone's). The rules only - no Android
 * here, so the JVM tests can hold each one. Storage and the Keystore key are
 * `platform/AtlasLockStore.kt`.
 *
 * What is kept is never the PIN or pattern: a random salt, a slow hash of
 * what was typed (PBKDF2), passed through a key that never leaves the phone's
 * security hardware. A copy of the file alone cannot be guessed at offline.
 *
 * The secret is handled as text: digits for a PIN, dot numbers 0-8 joined by
 * "-" for a pattern.
 */
object AtlasLock {

    enum class Kind(val wire: String, val word: String) {
        PIN("pin", "PIN"),
        PATTERN("pattern", "pattern"),
        ;

        companion object {
            fun fromWire(s: String?): Kind? = entries.firstOrNull { it.wire == s }
        }
    }

    const val PIN_MIN = 4
    const val PIN_MAX = 16
    const val PATTERN_MIN_DOTS = 4

    /** PBKDF2 rounds, the same figure the encrypted backup uses. */
    const val ROUNDS = 210_000

    private const val SALT_BYTES = 16

    /** Why [secret] cannot be used as a [kind], or null when it can. */
    fun refuse(kind: Kind, secret: String): String? = when (kind) {
        Kind.PIN -> when {
            !secret.all { it in '0'..'9' } -> "A PIN is digits only."
            secret.length < PIN_MIN -> "Use at least $PIN_MIN digits."
            secret.length > PIN_MAX -> "Use at most $PIN_MAX digits."
            else -> null
        }
        Kind.PATTERN ->
            if (dots(secret).size < PATTERN_MIN_DOTS) "Join at least $PATTERN_MIN_DOTS dots." else null
    }

    fun dots(secret: String): List<Int> = secret.split('-').mapNotNull { it.toIntOrNull() }

    fun patternSecret(dots: List<Int>): String = dots.joinToString("-")

    /**
     * The pattern after the finger reaches dot [next] (0-8, rows of three).
     * A dot already used is ignored; a straight line that jumps over an unused
     * dot takes that dot in on the way, as Android's own lock does.
     */
    fun extendPattern(path: List<Int>, next: Int): List<Int> {
        if (next !in 0..8 || next in path) return path
        val last = path.lastOrNull() ?: return listOf(next)
        val rows = last / 3 + next / 3
        val cols = last % 3 + next % 3
        if (rows % 2 == 0 && cols % 2 == 0) {
            val middle = (rows / 2) * 3 + cols / 2
            if (middle != last && middle != next && middle !in path) return path + middle + next
        }
        return path + next
    }

    // ------------------------------------------------------------- hashing --

    /** What is kept for one PIN or pattern. */
    data class Record(val kind: Kind, val salt: String, val rounds: Int, val mac: String)

    fun newSalt(random: SecureRandom = SecureRandom()): ByteArray =
        ByteArray(SALT_BYTES).also { random.nextBytes(it) }

    private fun slowHash(secret: String, salt: ByteArray, rounds: Int): ByteArray {
        val spec = PBEKeySpec(secret.toCharArray(), salt, rounds, 256)
        return try {
            SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
        } finally {
            spec.clearPassword()
        }
    }

    /** [pepper] is the Keystore-held HMAC in the app, a plain one in tests. */
    fun record(
        kind: Kind,
        secret: String,
        salt: ByteArray,
        rounds: Int = ROUNDS,
        pepper: (ByteArray) -> ByteArray,
    ): Record = Record(
        kind,
        Base64.getEncoder().encodeToString(salt),
        rounds,
        Base64.getEncoder().encodeToString(pepper(slowHash(secret, salt, rounds))),
    )

    /** Constant-time comparison; anything unreadable is "no". */
    fun matches(record: Record, secret: String, pepper: (ByteArray) -> ByteArray): Boolean {
        val salt = runCatching { Base64.getDecoder().decode(record.salt) }.getOrNull() ?: return false
        val mac = runCatching { Base64.getDecoder().decode(record.mac) }.getOrNull() ?: return false
        if (record.rounds <= 0) return false
        return MessageDigest.isEqual(mac, pepper(slowHash(secret, salt, record.rounds)))
    }

    // --------------------------------------------------------- wrong tries --

    /** This many wrong tries cost nothing extra. */
    const val FREE_TRIES = 5

    /** After this many the PIN or pattern is no longer accepted at all. */
    const val MAX_TRIES = 20

    /** How long to wait after the [failures]th wrong try in a row. */
    fun waitAfter(failures: Int): Long = when {
        failures < FREE_TRIES -> 0L
        failures == FREE_TRIES -> 30_000L
        failures == FREE_TRIES + 1 -> 60_000L
        failures == FREE_TRIES + 2 -> 2 * 60_000L
        failures == FREE_TRIES + 3 -> 5 * 60_000L
        else -> 15 * 60_000L
    }

    fun lockedOut(failures: Int): Boolean = failures >= MAX_TRIES

    /**
     * Milliseconds still to wait. [since] and [now] are time since the phone
     * started, so changing the clock does nothing. After a restart
     * ([sameBoot] false) the whole wait starts again.
     */
    fun waitLeft(failures: Int, since: Long, now: Long, sameBoot: Boolean): Long {
        val wait = waitAfter(failures)
        if (!sameBoot || now < since) return wait
        return (wait - (now - since)).coerceAtLeast(0L)
    }

    /** "30 seconds", "2 minutes": rounded up. */
    fun waitWords(ms: Long): String {
        val seconds = (ms + 999) / 1000
        if (seconds < 60) return if (seconds == 1L) "1 second" else "$seconds seconds"
        val minutes = (seconds + 59) / 60
        return if (minutes == 1L) "1 minute" else "$minutes minutes"
    }

    // --------------------------------------------------------------- words --

    fun lockedOutWords(kind: Kind): String =
        "Too many wrong tries. Atlas no longer accepts this ${kind.word}. Use your fingerprint " +
            "if you allowed it, or tap Forgot."

    fun wrongWords(kind: Kind, waitMs: Long): String =
        "Wrong ${kind.word}." + if (waitMs > 0) " Wait ${waitWords(waitMs)} before trying again." else ""

    const val FORGOT_TITLE = "Erase Atlas on this phone?"

    fun forgotWords(kind: Kind): String =
        "There is no way to read your ${kind.word} back. Erasing removes it, this phone's " +
            "pairing and everything Atlas keeps here, downloaded phone models included. Your PC " +
            "is not touched. To use Atlas on this phone again, pair it from your PC."

    const val FINGERPRINT_CHANGED =
        "A fingerprint was added or removed on this phone, so Atlas has stopped accepting " +
            "fingerprints with its own lock. If that was you, turn it on again in Security."

    const val FINGERPRINT_NOT_ON =
        "Fingerprint could not be turned on: add a fingerprint in Android's Settings first. " +
            "Your Atlas lock still works."
}
