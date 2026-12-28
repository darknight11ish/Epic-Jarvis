package com.jarvis.client.cloud

import android.content.Context
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** [PhoneOnlyCloud] joined to the phone's keys and the network. */
object PhoneOnlyCloudAndroid {

    private val roster = CloudRoster()

    private val writes = MutableStateFlow(0L)

    /** Climbs when the level changes, so a screen redraws. */
    val changes: StateFlow<Long> = writes.asStateFlow()

    fun level(context: Context): PhoneOnlyCloud.Level =
        PhoneOnlyCloudSettings(SharedPrefsLocalAiFlags(context)).level

    fun setLevel(context: Context, level: PhoneOnlyCloud.Level) {
        PhoneOnlyCloudSettings(SharedPrefsLocalAiFlags(context)).set(level)
        // A card waiting, or a "yes for this session", does not outlive a change of level.
        PhoneCloudAndroid.forget()
        writes.value = writes.value + 1
    }

    /** The first service that would be tried now, or null when no key is saved. */
    fun firstUsable(context: Context): CloudRoute? {
        val keys = CloudKeyStore(context)
        return roster.usable { keys.has(it.id) }.firstOrNull()
    }

    /** One send through the one check. [granted]: the person's tap, or the Cloud first level. */
    suspend fun send(context: Context, words: String, incognito: Boolean, granted: Boolean): PhoneCloudBackup.Result {
        val keys = CloudKeyStore(context)
        val client = PhoneCloudClient(keys)
        val on = level(context) != PhoneOnlyCloud.Level.OFF
        return PhoneCloudBackup(
            roster,
            { keys.has(it.id) },
            // No PC, so no Lockdown of its to honour.
            { CloudState(enabled = on, pcLockdown = false, incognito = incognito, granted = granted) },
            client::send,
        ).answer(words)
    }
}
