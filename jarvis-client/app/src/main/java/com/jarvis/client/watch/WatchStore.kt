// APPLE-WATCH-BRIDGE (docs/APPLE-WATCH-BRIDGE.md). Delete this folder to remove it.
package com.jarvis.client.watch

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * The Apple Watch feature's own saved state: the one switch (OFF unless the
 * owner turns it on), the upload password, and the history file.
 *
 * The password is kept the way [com.jarvis.client.data.TokenStore] keeps the
 * pairing token: AES-GCM under a key that never leaves the Android Keystore. It
 * is never logged and never sent anywhere. Its own key and its own file, so
 * removing this feature touches nothing of the pairing's.
 */
class WatchStore(context: Context) {
    private val app = context.applicationContext
    private val prefs = app.getSharedPreferences("apple_watch_bridge", Context.MODE_PRIVATE)
    private val file = File(app.filesDir, "apple_watch_history.json")

    var enabled: Boolean
        get() = prefs.getBoolean("enabled", false)
        set(value) = prefs.edit { putBoolean("enabled", value) }

    /** Empty when there is none, or it cannot be read just now. Nobody is let in with an empty one. */
    fun password(): String {
        val blob = prefs.getString("password_blob", null) ?: return ""
        return runCatching {
            val packed = Base64.decode(blob, Base64.NO_WRAP)
            val cipher = Cipher.getInstance(TRANSFORM)
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, packed, 0, IV_BYTES))
            String(cipher.doFinal(packed, IV_BYTES, packed.size - IV_BYTES), Charsets.UTF_8)
        }.getOrDefault("")
    }

    /** Makes and saves a new password. The old one stops working at once. */
    fun newPassword(): Boolean = runCatching {
        val cipher = Cipher.getInstance(TRANSFORM)
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val body = cipher.doFinal(ReceiverPassword.generate().toByteArray(Charsets.UTF_8))
        prefs.edit { putString("password_blob", Base64.encodeToString(cipher.iv + body, Base64.NO_WRAP)) }
    }.isSuccess

    fun history(): WatchHistory = synchronized(LOCK) {
        WatchHistory.from(runCatching { file.readText() }.getOrNull())
    }

    fun updateHistory(change: (WatchHistory) -> Unit) = synchronized(LOCK) {
        val history = history()
        change(history)
        val temp = File(file.path + ".tmp")
        temp.writeText(history.toJson())
        temp.renameTo(file)
        changes.value += 1
    }

    fun clearHistory() = synchronized(LOCK) {
        file.delete()
        changes.value += 1
    }

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getEntry(KEY_ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build(),
        )
        return generator.generateKey()
    }

    companion object {
        private const val KEY_ALIAS = "jarvis_apple_watch_key"
        private const val TRANSFORM = "AES/GCM/NoPadding"
        private const val IV_BYTES = 12
        private val LOCK = Any()

        private val changes = MutableStateFlow(0)

        /** Ticks when the history changes, so the screen reads it again. */
        val historyChanges = changes.asStateFlow()
    }
}
