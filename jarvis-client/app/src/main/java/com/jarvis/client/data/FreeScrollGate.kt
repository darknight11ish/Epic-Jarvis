package com.jarvis.client.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The check before "Scroll and read without asking" goes ON (the owner's pick
 * of 2026-12-30). On loosens, so it waits for this phone's own fingerprint or
 * PIN check; off is instant. The setting lives on the phone only, so the PC has
 * no card for it: the phone's check is the card.
 *
 * Words (typed or spoken) and the Settings switch can only ASK. Nothing here
 * turns it on: MainActivity shows the check and only a passed check saves it.
 * Pure, so `FreeScrollGateTest` holds each rule without a phone.
 */
class FreeScrollGate {

    /** One request waiting for its check. */
    data class Ask(val id: Int, val atMs: Long)

    private var latest = 0

    private val _asked = MutableStateFlow<Ask?>(null)

    /** The request the screen should show a check for, or null. */
    val asked: StateFlow<Ask?> = _asked.asStateFlow()

    fun request(nowMs: Long) {
        latest += 1
        _asked.value = Ask(latest, nowMs)
    }

    /** "Turn it off": also drops a request, even one whose check is showing. */
    fun cancel() {
        latest += 1
        _asked.value = null
    }

    /**
     * True when the check for [ask] should be shown now. An old request (Atlas
     * was not on screen when the words were said) is dropped, so no check ever
     * appears out of nowhere later.
     */
    fun take(ask: Ask, nowMs: Long, phoneLocked: Boolean): Boolean {
        if (_asked.value != ask) return false
        _asked.value = null
        return !phoneLocked && ask.id == latest && nowMs - ask.atMs in 0..SHOW_WITHIN_MS
    }

    /** After a passed check: false when he said off (or asked again) meanwhile. */
    fun stillWanted(ask: Ask): Boolean = ask.id == latest

    companion object {
        const val SHOW_WITHIN_MS = 60_000L
    }
}
