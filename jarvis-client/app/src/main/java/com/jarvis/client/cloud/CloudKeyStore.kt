package com.jarvis.client.cloud

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * The owner's free cloud keys ([CloudRoutes]), one per service, each
 * encrypted with AES/GCM under a key that never leaves the Android Keystore:
 * the same care the pairing token gets (data/TokenStore.kt, CLAUDE.md rule 3).
 * Never written in plain text, never logged, never backed up or moved to a new
 * phone (data_extraction_rules.xml excludes the whole app), and read only by
 * [PhoneCloudClient] to call that one service.
 */
class CloudKeyStore(context: Context) {

    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun has(routeId: String): Boolean = !prefs.getString(routeId, null).isNullOrEmpty()

    /** The key, or null when none is saved or it can no longer be read. */
    fun key(routeId: String): String? = synchronized(LOCK) {
        val blob = prefs.getString(routeId, null) ?: return null
        runCatching { decrypt(blob) }.getOrElse {
            // A key that no longer decrypts (a reset Keystore) is dropped, never guessed at.
            prefs.edit { remove(routeId) }
            null
        }?.takeIf { it.isNotBlank() }
    }

    /** Saves [key] for [routeId]; a blank key removes it. False when it could not be encrypted. */
    fun save(routeId: String, key: String): Boolean = synchronized(LOCK) {
        val clean = key.trim()
        if (clean.isEmpty()) { prefs.edit { remove(routeId) }; return true }
        val blob = runCatching { encrypt(clean) }.getOrNull() ?: return false
        prefs.edit { putString(routeId, blob) }
        true
    }

    fun remove(routeId: String) = synchronized(LOCK) { prefs.edit { remove(routeId) } }

    private fun secretKey(): SecretKey {
        val ks = KeyStore.getInstance(PROVIDER).apply { load(null) }
        (ks.getEntry(KEY_ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, PROVIDER)
        gen.init(
            KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build(),
        )
        return gen.generateKey()
    }

    private fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORM)
        cipher.init(Cipher.ENCRYPT_MODE, secretKey())
        val body = cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(cipher.iv + body, Base64.NO_WRAP)
    }

    private fun decrypt(blob: String): String {
        val packed = Base64.decode(blob, Base64.NO_WRAP)
        require(packed.size >= IV_BYTES + TAG_BITS / 8) { "ciphertext too short" }
        val cipher = Cipher.getInstance(TRANSFORM)
        cipher.init(Cipher.DECRYPT_MODE, secretKey(), GCMParameterSpec(TAG_BITS, packed, 0, IV_BYTES))
        return String(cipher.doFinal(packed, IV_BYTES, packed.size - IV_BYTES), Charsets.UTF_8)
    }

    companion object {
        const val PREFS = "phone_cloud_keys"
        const val KEY_ALIAS = "atlas_phone_cloud_keys_key"
        const val PROVIDER = "AndroidKeyStore"
        const val TRANSFORM = "AES/GCM/NoPadding"
        const val IV_BYTES = 12
        const val TAG_BITS = 128
        private val LOCK = Any()
    }
}
