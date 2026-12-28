package com.jarvis.client.offline

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import com.jarvis.client.localai.LocalAiFlagStore
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import java.io.File
import java.security.KeyStore
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The Android half of [PhoneChats]: the file in the app's own folder (not
 * backed up; the app has backups off), locked with an AES-GCM key that stays in
 * Android's Keystore - the same shape as the phone's copy of the key facts.
 */
object PhoneChatsAndroid {

    const val KEY_ALIAS = "atlas_phone_chats_key"

    private val writes = MutableStateFlow(0L)

    /** Climbs whenever the chats or the switch change, so a screen redraws. */
    val changes: StateFlow<Long> = writes.asStateFlow()

    fun changed() {
        writes.value += 1
    }

    fun store(context: Context): PhoneChats =
        PhoneChats(File(context.applicationContext.filesDir, PhoneChats.FILE_NAME), KeystoreSeal)

    fun settings(context: Context): PhoneChatsSettings =
        PhoneChatsSettings(SharedPrefsLocalAiFlags(context))

    private object KeystoreSeal : PhoneChats.Seal {
        private const val PROVIDER = "AndroidKeyStore"
        private const val TRANSFORM = "AES/GCM/NoPadding"
        private const val IV_BYTES = 12
        private const val TAG_BITS = 128

        private fun key(): SecretKey {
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

        override fun seal(plain: String): String {
            val cipher = Cipher.getInstance(TRANSFORM)
            cipher.init(Cipher.ENCRYPT_MODE, key())
            val body = cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
            return Base64.encodeToString(cipher.iv + body, Base64.NO_WRAP)
        }

        override fun open(blob: String): String? = try {
            val packed = Base64.decode(blob, Base64.NO_WRAP)
            val cipher = Cipher.getInstance(TRANSFORM)
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(TAG_BITS, packed, 0, IV_BYTES))
            String(cipher.doFinal(packed, IV_BYTES, packed.size - IV_BYTES), Charsets.UTF_8)
        } catch (e: AEADBadTagException) {
            null // Not this key's file, or damaged: it will never open.
        } catch (e: IllegalArgumentException) {
            null // Cut short or not our text.
        }
    }
}

/** The "Keep these chats" switch: on until the owner turns it off. */
class PhoneChatsSettings(private val store: LocalAiFlagStore) {
    var keep: Boolean
        get() = store.readBoolean(KEY, true)
        set(value) {
            store.writeBoolean(KEY, value)
            PhoneChatsAndroid.changed()
        }

    companion object {
        const val KEY = "phone_chats_keep"
    }
}
