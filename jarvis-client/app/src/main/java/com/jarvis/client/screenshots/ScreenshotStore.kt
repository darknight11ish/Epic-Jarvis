package com.jarvis.client.screenshots

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * The words read from this phone's screenshots, kept on this phone only, in one
 * file encrypted with a key in the Android Keystore (AES/GCM, like the other
 * private copies this app keeps). Not backed up and never sent.
 */
object ScreenshotStore {

    private const val PREFS = "screenshots"
    private const val KEY_ON = "on"
    private const val KEY_CHARGING = "while_charging"
    private const val FILE = "screenshots.bin"
    private const val ALIAS = "atlas_screenshots"
    private const val PROVIDER = "AndroidKeyStore"
    private const val TRANSFORM = "AES/GCM/NoPadding"
    private const val IV_BYTES = 12
    private val LIST = ListSerializer(Shot.serializer())

    private val lock = Any()
    private var cache: List<Shot>? = null
    private var prints: ScreenshotPrints? = null

    private val changes = MutableStateFlow(0)
    /** Bumped on every change, so an open screen reads again. */
    val version: StateFlow<Int> = changes

    private fun prefs(context: Context) = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun isOn(context: Context): Boolean = prefs(context).getBoolean(KEY_ON, false)

    fun setOn(context: Context, on: Boolean) {
        prefs(context).edit { putBoolean(KEY_ON, on) }
        changes.value++
    }

    fun readWhileCharging(context: Context): Boolean = prefs(context).getBoolean(KEY_CHARGING, true)

    fun setReadWhileCharging(context: Context, on: Boolean) {
        prefs(context).edit { putBoolean(KEY_CHARGING, on) }
        changes.value++
    }

    fun load(context: Context): List<Shot> = synchronized(lock) {
        cache ?: read(context).also { cache = it }
    }

    fun save(context: Context, shots: List<Shot>) = synchronized(lock) {
        val file = File(context.applicationContext.filesDir, FILE)
        if (shots.isEmpty()) {
            file.delete()
        } else {
            val cipher = Cipher.getInstance(TRANSFORM)
            cipher.init(Cipher.ENCRYPT_MODE, key())
            val body = cipher.doFinal(Json.encodeToString(LIST, shots).toByteArray(Charsets.UTF_8))
            val part = File(file.parentFile, "$FILE.part")
            part.writeBytes(cipher.iv + body)
            if (!part.renameTo(file)) {
                file.delete()
                part.renameTo(file)
            }
        }
        cache = shots
        prints = null
        changes.value++
    }

    /** Changes the kept list in one step, so two writers never undo each other. */
    fun change(context: Context, how: (List<Shot>) -> List<Shot>) = synchronized(lock) {
        val before = load(context)
        val after = how(before)
        if (after != before) save(context, after)
    }

    /** Changes one screenshot's entry. */
    fun update(context: Context, id: Long, how: (Shot) -> Shot) =
        change(context) { list -> list.map { if (it.id == id) how(it) else it } }

    /**
     * Turns reading off and deletes every word, note and collection kept. The
     * pictures are not touched. Off first, so a read in progress adds nothing.
     */
    fun forgetAll(context: Context) = synchronized(lock) {
        setOn(context, false)
        save(context, emptyList())
    }

    /** True when [text] holds words from a kept screenshot (the free cloud asks this). */
    fun carries(context: Context, text: String): Boolean = synchronized(lock) {
        (prints ?: ScreenshotPrints(load(context)).also { prints = it }).carries(text)
    }

    private fun read(context: Context): List<Shot> {
        val file = File(context.applicationContext.filesDir, FILE)
        if (!file.isFile) return emptyList()
        return runCatching {
            val packed = file.readBytes()
            val cipher = Cipher.getInstance(TRANSFORM)
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, packed, 0, IV_BYTES))
            Json { ignoreUnknownKeys = true }.decodeFromString(
                LIST,
                String(cipher.doFinal(packed, IV_BYTES, packed.size - IV_BYTES), Charsets.UTF_8),
            )
        }.getOrElse {
            // A copy that no longer decrypts (a reset key) is dropped; the pictures are read again.
            file.delete()
            emptyList()
        }
    }

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance(PROVIDER).apply { load(null) }
        (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, PROVIDER)
        gen.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build(),
        )
        return gen.generateKey()
    }
}

/**
 * "Open Screenshots, searching for this" from a chat line: the screen takes it
 * once. The words stay in memory and go nowhere else.
 */
object ScreenshotAsks {
    data class Show(val query: String = "", val kind: Kind? = null, val forget: Boolean = false)

    private val waiting = MutableStateFlow<Show?>(null)
    val pending: StateFlow<Show?> = waiting

    fun ask(show: Show) {
        waiting.value = show
    }

    fun taken() {
        waiting.value = null
    }
}
