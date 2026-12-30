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

    /** The services a card would name now, in order; empty when none is ready ([CloudRoster.onCard]). */
    fun cardRoutes(context: Context): List<CloudRoute> {
        val keys = CloudKeyStore(context)
        return roster.onCard { keys.has(it.id) }
    }

    /** True while a "yes for this session" covers a service that could be asked now. */
    fun sessionReady(context: Context): Boolean {
        val keys = CloudKeyStore(context)
        return roster.usable { keys.has(it.id) }.any(PhoneCloudAndroid::sessionCovers)
    }

    /** A question the person said yes to on a card, sent alone to the services that card named. */
    suspend fun sendAsked(context: Context, question: String, incognito: Boolean): PhoneCloudBackup.Result {
        val result = send(context, question, incognito) { PhoneCloudAndroid.named(it) }
        PhoneCloudAndroid.spendOnce()
        return result
    }

    /** At "Cloud first" only, with no card: [words] to the services its turn-on text named. */
    suspend fun sendFirst(context: Context, words: String, incognito: Boolean): PhoneCloudBackup.Result =
        send(context, words, incognito) {
            if (level(context) == PhoneOnlyCloud.Level.FIRST) PhoneOnlyCloud.FIRST_NAMED else emptySet()
        }

    /** One send through the one check. [named]: the services (ids) the person's yes covers. */
    private suspend fun send(
        context: Context,
        words: String,
        incognito: Boolean,
        named: (String) -> Set<String>,
    ): PhoneCloudBackup.Result {
        val keys = CloudKeyStore(context)
        val client = PhoneCloudClient(keys)
        return PhoneCloudBackup(
            roster,
            { keys.has(it.id) },
            // No PC, so no Lockdown of its to honour.
            { q ->
                CloudState(
                    enabled = level(context) != PhoneOnlyCloud.Level.OFF,
                    pcLockdown = false,
                    incognito = incognito,
                    named = named(q),
                    fromScreenshot = PhoneCloudAndroid.fromScreenshot(context, q),
                )
            },
            client::send,
        ).answer(words)
    }
}
