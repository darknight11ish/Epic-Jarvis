package com.jarvis.client.cloud

import android.content.Context
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The phone's free cloud backup, held for the app's life: the card waiting
 * for the owner's tap ([ask]), the "Yes for this session" grant and which
 * services are resting. The rules are in `PhoneCloud.kt`; this only joins
 * them to the Keystore and the network. [com.jarvis.client.JarvisRuntime]
 * decides when to offer and shows the answers.
 */
object PhoneCloudAndroid {

    /**
     * A question waiting on the card. [shown] is the line put in the chat
     * while it waits, which the answer replaces; [kept] is the "kept for your
     * PC" line, if the question was also kept.
     */
    data class Ask(val question: String, val route: CloudRoute, val shown: String, val kept: String?)

    private val _ask = MutableStateFlow<Ask?>(null)
    val ask: StateFlow<Ask?> = _ask.asStateFlow()

    private val grant = CloudGrant()
    private val roster = CloudRoster()

    /** Bumped when a key is saved or removed, so the Local AI plate redraws. */
    private val _keysChanged = MutableStateFlow(0L)
    val keysChanged: StateFlow<Long> = _keysChanged.asStateFlow()

    fun settings(context: Context) = PhoneCloudSettings(SharedPrefsLocalAiFlags(context))

    private fun keys(context: Context) = CloudKeyStore(context)

    private const val NEVER_KEY = "cloud_never_send"

    private fun prefs(context: Context) = context.applicationContext
        .getSharedPreferences(com.jarvis.client.localai.LocalAiSettings.PREFS, Context.MODE_PRIVATE)

    /** The PC's never-send list as last heard; null when the saved copy is broken. */
    fun neverSend(context: Context): List<String>? {
        val saved = prefs(context).getString(NEVER_KEY, null) ?: return emptyList()
        return runCatching {
            val array = org.json.JSONArray(saved)
            (0 until array.length()).map { array.getString(it) }
        }.getOrNull()
    }

    fun noteNeverSend(context: Context, words: List<String>) {
        prefs(context).edit().putString(NEVER_KEY, org.json.JSONArray(words).toString()).apply()
    }

    private const val LOG_KEY = "cloud_log"

    /** The phone's own cloud sends, oldest first. */
    fun cloudLog(context: Context): List<PhoneCloudLog.Entry> = runCatching {
        val array = org.json.JSONArray(prefs(context).getString(LOG_KEY, "[]"))
        (0 until array.length()).map { i ->
            val o = array.getJSONObject(i)
            PhoneCloudLog.Entry(o.getLong("at"), o.getString("company"), o.getBoolean("answered"))
        }
    }.getOrDefault(emptyList())

    private fun noteSend(context: Context, company: String, answered: Boolean) {
        val list = PhoneCloudLog.add(
            cloudLog(context), PhoneCloudLog.Entry(System.currentTimeMillis(), company, answered),
        )
        val array = org.json.JSONArray()
        list.forEach {
            array.put(org.json.JSONObject().put("at", it.at).put("company", it.company)
                .put("answered", it.answered))
        }
        prefs(context).edit().putString(LOG_KEY, array.toString()).apply()
    }

    /** The first service that would be tried now, or null when none is ready. */
    fun firstUsable(context: Context): CloudRoute? {
        val k = keys(context)
        return roster.usable { k.has(it.id) }.firstOrNull()
    }

    /** True while "Yes for this session" holds. */
    val sessionGranted: Boolean get() = grant.active

    /** "Keep this local" ends the session yes, and takes a waiting card down. */
    fun endSession() {
        grant.end()
        _ask.value = null
    }

    /** Puts the card up for [question]. */
    fun showCard(question: String, route: CloudRoute, shown: String, kept: String?) {
        _ask.value = Ask(question, route, shown, kept)
    }

    /** Takes the card down and records the owner's answer. Returns the card's question, or null. */
    fun answerCard(answer: CloudGrant.Answer): Ask? {
        val held = _ask.value ?: return null
        _ask.value = null
        grant.answer(answer, held.question)
        return held
    }

    /** Sends one question, if the one check ([CloudPermit]) allows it, trying the services in order. */
    suspend fun answer(
        context: Context,
        question: String,
        incognito: Boolean,
        pcOffline: Boolean = false,
    ): PhoneCloudBackup.Result {
        val k = keys(context)
        val client = PhoneCloudClient(k)
        val s = settings(context)
        val result = PhoneCloudBackup(
            roster,
            { k.has(it.id) },
            { q -> CloudState(s.enabled, s.pcLockdown, incognito, grant.allows(q), pcOffline, neverSend(context)) },
            { permit ->
                client.send(permit).also {
                    noteSend(context, permit.route.name, it is CloudOutcome.Answered)
                }
            },
        ).answer(question)
        grant.spend()
        return result
    }

    fun setEnabled(context: Context, on: Boolean) {
        settings(context).setEnabled(on)
        if (!on) {
            grant.end()
            _ask.value = null
        }
    }

    fun hasKey(context: Context, routeId: String) = keys(context).has(routeId)

    fun keyRefused(routeId: String) = roster.isRefused(routeId)

    fun saveKey(context: Context, routeId: String, key: String): Boolean {
        val ok = keys(context).save(routeId, key)
        if (ok) roster.keySaved(routeId)
        _keysChanged.value = _keysChanged.value + 1
        return ok
    }

    fun removeKey(context: Context, routeId: String) {
        keys(context).remove(routeId)
        _keysChanged.value = _keysChanged.value + 1
    }
}
