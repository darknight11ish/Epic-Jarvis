package com.jarvis.client.cloud

import android.content.Context
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import com.jarvis.client.screenshots.ScreenshotStore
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
     * PC" line, if the question was also kept. [routes] are the services the
     * card names, and the only ones a yes on it covers.
     */
    data class Ask(val question: String, val routes: List<CloudRoute>, val shown: String, val kept: String?)

    private val _ask = MutableStateFlow<Ask?>(null)
    val ask: StateFlow<Ask?> = _ask.asStateFlow()

    private val grant = CloudGrant()
    private val roster = CloudRoster()

    /** Bumped when a key is saved or removed, so the Local AI plate redraws. */
    private val _keysChanged = MutableStateFlow(0L)
    val keysChanged: StateFlow<Long> = _keysChanged.asStateFlow()

    fun settings(context: Context) = PhoneCloudSettings(SharedPrefsLocalAiFlags(context))

    private fun keys(context: Context) = CloudKeyStore(context)

    /** The services a card would name now, in order; empty when none is ready ([CloudRoster.onCard]). */
    fun cardRoutes(context: Context): List<CloudRoute> {
        val k = keys(context)
        return roster.onCard { k.has(it.id) }
    }

    /** True while a "Yes for this session" covers a service that could be asked now. */
    fun sessionReady(context: Context): Boolean {
        val k = keys(context)
        return roster.usable { k.has(it.id) }.any(grant::covers)
    }

    /** True while "Yes for this session" holds and its card named [route]. */
    fun sessionCovers(route: CloudRoute): Boolean = grant.covers(route)

    /** The services (ids) the owner's yes named for [question]. */
    fun named(question: String): Set<String> = grant.named(question)

    /** "Send once" is used up. */
    fun spendOnce() = grant.spend()

    /** Words from this phone's screenshots never reach a cloud model (2026-12-27). */
    fun fromScreenshot(context: Context, words: String): Boolean = ScreenshotStore.carries(context, words)

    /** Puts the card up for [question]. */
    fun showCard(question: String, routes: List<CloudRoute>, shown: String, kept: String?) {
        _ask.value = Ask(question, routes, shown, kept)
    }

    /** Takes the card down and records the owner's answer. Returns the card's question, or null. */
    fun answerCard(answer: CloudGrant.Answer): Ask? {
        val held = _ask.value ?: return null
        _ask.value = null
        grant.answer(answer, held.question, held.routes)
        return held
    }

    /** Sends one question, if the one check ([CloudPermit]) allows it, trying the services in order. */
    suspend fun answer(context: Context, question: String, incognito: Boolean): PhoneCloudBackup.Result {
        val k = keys(context)
        val client = PhoneCloudClient(k)
        val s = settings(context)
        val result = PhoneCloudBackup(
            roster,
            { k.has(it.id) },
            { q ->
                CloudState(
                    enabled = s.enabled,
                    pcLockdown = s.pcLockdown,
                    incognito = incognito,
                    named = named(q),
                    fromScreenshot = fromScreenshot(context, q),
                )
            },
            client::send,
        ).answer(question)
        spendOnce()
        return result
    }

    fun setEnabled(context: Context, on: Boolean) {
        settings(context).setEnabled(on)
        if (!on) {
            grant.end()
            _ask.value = null
        }
    }

    /** Takes any card down and ends a "yes for this session". */
    fun forget() {
        grant.end()
        _ask.value = null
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
