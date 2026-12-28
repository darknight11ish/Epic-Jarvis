package com.jarvis.client.platform

import android.app.ActivityManager
import android.content.Context
import android.os.SystemClock
import android.provider.Settings
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import com.jarvis.client.data.AtlasLock
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.PrivateKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import javax.crypto.KeyGenerator
import javax.crypto.Mac
import javax.crypto.SecretKey

/**
 * Where Atlas's own PIN or pattern lives (`data/AtlasLock.kt` has the rules).
 *
 * Its own small preferences file, written with `commit` so a wrong try is on
 * disk before the answer is shown. The app is not backed up
 * (`allowBackup="false"`). Nothing here is logged.
 *
 * Two Keystore keys:
 *  - an HMAC key the stored hash passes through, so the file alone is useless;
 *  - a "fingerprint watch" key that Android destroys when a fingerprint is
 *    added. While it is alive, the fingerprints are the ones enrolled when the
 *    owner allowed them. Someone who knows the phone's PIN and adds their own
 *    finger does not get into Atlas with it.
 */
class AtlasLockStore(context: Context) {

    private val app = context.applicationContext
    private val prefs = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** How one typed PIN or pattern was taken. */
    sealed interface Answer {
        data object Right : Answer
        data class Wrong(val waitMs: Long) : Answer
        data class Wait(val waitMs: Long) : Answer
        data object LockedOut : Answer

        /** The record or its key cannot be read. Nothing is let in. */
        data object Unreadable : Answer
    }

    fun kind(): AtlasLock.Kind? = AtlasLock.Kind.fromWire(prefs.getString(KIND, null))

    /** Keeps a new PIN or pattern, replacing any old one. False when it could not. */
    fun save(kind: AtlasLock.Kind, secret: String): Boolean = runCatching {
        if (AtlasLock.refuse(kind, secret) != null) return@runCatching false
        val record = AtlasLock.record(kind, secret, AtlasLock.newSalt()) { pepper(it, create = true) }
        prefs.edit()
            .putString(KIND, record.kind.wire)
            .putString(SALT, record.salt)
            .putInt(ROUNDS, record.rounds)
            .putString(MAC, record.mac)
            .remove(FAILURES)
            .commit()
    }.getOrDefault(false)

    /** Slow on purpose (PBKDF2): call it off the main thread. */
    @Synchronized
    fun verify(secret: String): Answer = runCatching<Answer> {
        val record = read() ?: return@runCatching Answer.Unreadable
        val failures = prefs.getInt(FAILURES, 0)
        if (AtlasLock.lockedOut(failures)) return@runCatching Answer.LockedOut
        val left = waitLeft()
        if (left > 0) return@runCatching Answer.Wait(left)
        // Counted before it is checked, so closing the app mid-check is not a free try.
        stamp(failures + 1)
        if (AtlasLock.matches(record, secret) { pepper(it, create = false) }) {
            clearFailures()
            Answer.Right
        } else if (AtlasLock.lockedOut(failures + 1)) {
            Answer.LockedOut
        } else {
            Answer.Wrong(AtlasLock.waitAfter(failures + 1))
        }
    }.getOrDefault(Answer.Unreadable)

    fun lockedOut(): Boolean = AtlasLock.lockedOut(prefs.getInt(FAILURES, 0))

    /** Milliseconds to wait before the next try; 0 when one may be made now. */
    fun waitLeft(): Long {
        val failures = prefs.getInt(FAILURES, 0)
        if (failures < AtlasLock.FREE_TRIES) return 0L
        val sameBoot = prefs.getInt(BOOT, -1) == bootCount()
        val left = AtlasLock.waitLeft(
            failures,
            since = prefs.getLong(SINCE, 0L),
            now = SystemClock.elapsedRealtime(),
            sameBoot = sameBoot,
        )
        // After a restart the wait starts again from now, once.
        if (!sameBoot) stamp(failures)
        return left
    }

    fun clearFailures() {
        prefs.edit().remove(FAILURES).commit()
    }

    /** Forgets the PIN or pattern and both keys. */
    fun clear() {
        prefs.edit().clear().commit()
        runCatching { keys().deleteEntry(PEPPER_ALIAS) }
        disarmFingerprint()
    }

    // ------------------------------------------------- the fingerprint watch --

    /** Starts trusting the fingerprints enrolled now. False when there are none. */
    fun armFingerprint(): Boolean = runCatching {
        disarmFingerprint()
        val spec = KeyGenParameterSpec.Builder(WATCH_ALIAS, KeyProperties.PURPOSE_SIGN)
            .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
            .setDigests(KeyProperties.DIGEST_SHA256)
            .setUserAuthenticationRequired(true)
            .setUserAuthenticationParameters(0, KeyProperties.AUTH_BIOMETRIC_STRONG)
            .setInvalidatedByBiometricEnrollment(true)
            .build()
        KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, PROVIDER)
            .apply { initialize(spec) }
            .generateKeyPair()
        true
    }.getOrDefault(false)

    fun disarmFingerprint() {
        runCatching { keys().deleteEntry(WATCH_ALIAS) }
    }

    /**
     * A signature for `BiometricPrompt.CryptoObject`, or null once the
     * enrolled fingerprints have changed (or the watch was never set).
     */
    fun fingerprintSignature(): Signature? = runCatching {
        val key = keys().getKey(WATCH_ALIAS, null) as? PrivateKey ?: return@runCatching null
        Signature.getInstance("SHA256withECDSA").apply { initSign(key) }
    }.getOrNull()

    /** Erases everything the app keeps. Android closes Atlas as it does. */
    fun eraseAtlas(): Boolean =
        app.getSystemService(ActivityManager::class.java)?.clearApplicationUserData() == true

    // --------------------------------------------------------------- inside --

    private fun read(): AtlasLock.Record? {
        val kind = kind() ?: return null
        val salt = prefs.getString(SALT, null) ?: return null
        val mac = prefs.getString(MAC, null) ?: return null
        return AtlasLock.Record(kind, salt, prefs.getInt(ROUNDS, 0), mac)
    }

    private fun stamp(failures: Int) {
        prefs.edit()
            .putInt(FAILURES, failures)
            .putLong(SINCE, SystemClock.elapsedRealtime())
            .putInt(BOOT, bootCount())
            .commit()
    }

    private fun bootCount(): Int =
        runCatching { Settings.Global.getInt(app.contentResolver, Settings.Global.BOOT_COUNT) }
            .getOrDefault(0)

    private fun keys(): KeyStore = KeyStore.getInstance(PROVIDER).apply { load(null) }

    private fun pepper(input: ByteArray, create: Boolean): ByteArray {
        val key = keys().getKey(PEPPER_ALIAS, null) as? SecretKey
            ?: if (create) newPepper() else throw java.security.KeyStoreException("no lock key")
        return Mac.getInstance("HmacSHA256").apply { init(key) }.doFinal(input)
    }

    private fun newPepper(): SecretKey =
        KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_HMAC_SHA256, PROVIDER).apply {
            init(KeyGenParameterSpec.Builder(PEPPER_ALIAS, KeyProperties.PURPOSE_SIGN).build())
        }.generateKey()

    private companion object {
        const val PREFS = "atlas_lock"
        const val PROVIDER = "AndroidKeyStore"
        const val PEPPER_ALIAS = "atlas_lock_pepper_v1"
        const val WATCH_ALIAS = "atlas_lock_fingerprint_v1"

        const val KIND = "kind"
        const val SALT = "salt"
        const val ROUNDS = "rounds"
        const val MAC = "mac"
        const val FAILURES = "failures"
        const val SINCE = "since"
        const val BOOT = "boot"
    }
}
