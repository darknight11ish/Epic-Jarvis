package com.jarvis.client

import com.jarvis.client.data.AtlasLock
import com.jarvis.client.data.CheckAvailability
import com.jarvis.client.data.CheckMethod
import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.net.AppSettingRoute
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Atlas's own PIN or pattern (the owner, 2026-12-26): what may be chosen, what
 * is kept, how wrong tries are slowed, and that changing the lock always asks
 * for the current one. Every PIN here is a test PIN.
 */
class AtlasLockTest {

    private val pepper: (ByteArray) -> ByteArray = { input ->
        Mac.getInstance("HmacSHA256")
            .apply { init(SecretKeySpec("a test key".toByteArray(), "HmacSHA256")) }
            .doFinal(input)
    }

    private fun record(secret: String) =
        AtlasLock.record(AtlasLock.Kind.PIN, secret, AtlasLock.newSalt(), rounds = 1000, pepper = pepper)

    @Test
    fun `a PIN is digits, four to sixteen of them`() {
        assertNull(AtlasLock.refuse(AtlasLock.Kind.PIN, "2580"))
        assertNotNull(AtlasLock.refuse(AtlasLock.Kind.PIN, "258"))
        assertNotNull(AtlasLock.refuse(AtlasLock.Kind.PIN, "12345678901234567"))
        assertNotNull(AtlasLock.refuse(AtlasLock.Kind.PIN, "25a0"))
    }

    @Test
    fun `a pattern joins at least four dots and takes in the ones it crosses`() {
        assertNotNull(AtlasLock.refuse(AtlasLock.Kind.PATTERN, "0-1-2"))
        assertNull(AtlasLock.refuse(AtlasLock.Kind.PATTERN, "0-1-2-5"))
        var path = AtlasLock.extendPattern(emptyList(), 0)
        path = AtlasLock.extendPattern(path, 2)
        assertEquals(listOf(0, 1, 2), path)
        path = AtlasLock.extendPattern(path, 6)
        assertEquals(listOf(0, 1, 2, 4, 6), path)
        // A dot already used is not taken twice, and a knight's move crosses nothing.
        assertEquals(path, AtlasLock.extendPattern(path, 4))
        assertEquals(listOf(0, 5), AtlasLock.extendPattern(listOf(0), 5))
        assertEquals(listOf(0, 4, 8), AtlasLock.extendPattern(listOf(0), 8))
    }

    @Test
    fun `only the hash is kept, and only the right PIN matches it`() {
        val kept = record("2580")
        assertFalse("2580" in kept.toString())
        assertTrue(AtlasLock.matches(kept, "2580", pepper))
        assertFalse(AtlasLock.matches(kept, "2581", pepper))
        // The same PIN kept twice does not look the same (the salt).
        assertFalse(record("2580").mac == kept.mac)
        // Without the phone's own key the file cannot be checked.
        assertFalse(AtlasLock.matches(kept, "2580") { it })
        assertFalse(AtlasLock.matches(kept.copy(salt = "!!"), "2580", pepper))
        assertFalse(AtlasLock.matches(kept.copy(rounds = 0), "2580", pepper))
    }

    @Test
    fun `wrong tries wait longer and longer, then stop counting at all`() {
        assertEquals(0L, AtlasLock.waitAfter(4))
        assertEquals(30_000L, AtlasLock.waitAfter(5))
        assertTrue(AtlasLock.waitAfter(9) > AtlasLock.waitAfter(8))
        assertEquals(AtlasLock.waitAfter(9), AtlasLock.waitAfter(19))
        assertFalse(AtlasLock.lockedOut(19))
        assertTrue(AtlasLock.lockedOut(20))
    }

    @Test
    fun `a restart does not shorten the wait`() {
        assertEquals(20_000L, AtlasLock.waitLeft(5, since = 1_000, now = 11_000, sameBoot = true))
        assertEquals(0L, AtlasLock.waitLeft(5, since = 1_000, now = 61_000, sameBoot = true))
        assertEquals(30_000L, AtlasLock.waitLeft(5, since = 1_000, now = 61_000, sameBoot = false))
        assertEquals(30_000L, AtlasLock.waitLeft(5, since = 99_000, now = 1_000, sameBoot = true))
        assertEquals("30 seconds", AtlasLock.waitWords(30_000))
        assertEquals("2 minutes", AtlasLock.waitWords(61_000))
    }

    @Test
    fun `changing the lock asks for the current one, even to something stricter`() {
        val phone = Security()
        assertTrue(SecurityRules.lockChanged(phone, phone.copy(method = CheckMethod.ATLAS_PIN)))
        assertTrue(SecurityRules.lockChanged(phone, phone.copy(method = CheckMethod.FINGERPRINT_ONLY)))
        val own = Security(method = CheckMethod.ATLAS_PATTERN, atlasFingerprint = true)
        assertTrue(SecurityRules.lockChanged(own, own.copy(atlasFingerprint = false)))
        assertFalse(SecurityRules.lockChanged(own, own.copy(appLock = true)))
    }

    @Test
    fun `Atlas's own lock counts as a lock, and needs the phone's screen lock to set`() {
        val own = Security(method = CheckMethod.ATLAS_PIN)
        assertTrue(own.anyLockOn)
        assertNotNull(SecurityRules.refuseTightening(own, CheckAvailability.NOT_SET_UP))
        assertNull(SecurityRules.refuseTightening(own, CheckAvailability.READY))
    }

    @Test
    fun `the choice survives storage and the fingerprint is off unless saved on`() {
        val own = Security(method = CheckMethod.ATLAS_PIN, atlasFingerprint = true)
        val stored = SecurityRules.toStored(own)
        assertEquals(own, SecurityRules.fromStored { stored[it] })
        assertFalse(SecurityRules.fromStored { null }.atlasFingerprint)
    }

    @Test
    fun `the lock screen and the card say what will be asked`() {
        assertEquals(
            "Use your Atlas pattern to open it.",
            SecurityRules.lockedDetail(Security(method = CheckMethod.ATLAS_PATTERN)),
        )
        assertEquals(
            "Use your fingerprint or Atlas PIN to open it.",
            SecurityRules.lockedDetail(Security(method = CheckMethod.ATLAS_PIN, atlasFingerprint = true)),
        )
    }

    @Test
    fun `the chat route names only the four locks`() {
        for (value in AppSettingRoute.PHONE_KEYS.getValue("unlock_method")) {
            assertNotNull(value, AppSettingRoute.unlockMethod(value))
        }
        assertEquals(CheckMethod.ATLAS_PIN, AppSettingRoute.unlockMethod("atlas_pin"))
        assertNull(AppSettingRoute.unlockMethod("off"))
    }
}
