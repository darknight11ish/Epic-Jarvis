package com.jarvis.client.localai

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * The encrypted copy of the owner's pinned facts on this phone
 * ([ConnectedHelpSettings.keyFacts]): AES/GCM under a key kept in the Android
 * Keystore, the same shape the app already uses for captured notifications,
 * so the words are never written in plain text. Read only to put them in the
 * phone's own model's instructions; never sent anywhere. [clear] removes the
 * copy, and turning the switch off calls it.
 */
class KeyFactsStore(context: Context) {

    private val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** The kept facts, or an empty list when none are kept or the copy cannot be read. */
    fun load(): List<String> = synchronized(LOCK) {
        val blob = prefs.getString(KEY_ENC, null) ?: return emptyList()
        runCatching { Json.decodeFromString(LIST, decrypt(blob)) }.getOrElse {
            // A copy that no longer decrypts (a reset key) is dropped, never guessed at.
            prefs.edit { remove(KEY_ENC).remove(KEY_AT) }
            emptyList()
        }
    }

    /** When the copy was last refreshed from the PC, in milliseconds, or 0 when never. */
    fun savedAt(): Long = prefs.getLong(KEY_AT, 0L)

    /** Replaces the copy with [facts], already chosen by [KeyFacts.select]. */
    fun save(facts: List<String>, now: Long = System.currentTimeMillis()) = synchronized(LOCK) {
        val blob = runCatching { encrypt(Json.encodeToString(LIST, facts)) }.getOrNull()
        if (blob == null) {
            prefs.edit { remove(KEY_ENC).remove(KEY_AT) }
            return
        }
        prefs.edit { putString(KEY_ENC, blob).putLong(KEY_AT, now) }
    }

    /** Deletes the copy. */
    fun clear() = synchronized(LOCK) { prefs.edit { remove(KEY_ENC).remove(KEY_AT) } }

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
        const val PREFS = "local_ai_key_facts"
        const val KEY_ENC = "facts_enc"
        const val KEY_AT = "facts_at"
        const val KEY_ALIAS = "atlas_phone_key_facts_key"
        const val PROVIDER = "AndroidKeyStore"
        const val TRANSFORM = "AES/GCM/NoPadding"
        const val IV_BYTES = 12
        const val TAG_BITS = 128

        /** How often the copy is refreshed while the PC is connected. */
        const val REFRESH_MILLIS = 15L * 60 * 1000

        private val LIST = ListSerializer(String.serializer())
        private val LOCK = Any()
    }
}
