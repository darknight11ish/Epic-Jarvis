package com.jarvis.client.offline

import com.jarvis.client.localai.LocalAiFlagStore
import java.io.IOException

/**
 * The phone's Offline switch (phone-only plan, step 1 part B, 2026-12-26):
 * "Offline: Atlas uses no internet from this phone."
 *
 * The app opens five kinds of connection. With Offline on:
 *
 *  - **Your own PC**, over your private network: still works. It goes straight
 *    between your own devices, so it is not "the internet" here. ([com.jarvis.client.net.JarvisApi]
 *    is the only client that does not carry the guard, and a test pins that.)
 *  - **The free cloud model**: blocked, and never offered. No "this once" either.
 *  - **Model downloads** (a pasted link, a recommended model, Atlas's speech
 *    model): blocked, and a running one stops when the switch goes on.
 *  - **The update check**: blocked, also when the PC's own offline mode is on.
 *  - **The update download**: blocked.
 *
 * A tap on something that needs the internet asks "Offline is on. Allow this
 * one download?", and the yes is a [Pass] for that one job: it rides on that
 * job's requests only and ends with it. One guard (PhoneOfflineGuard.kt) sits on
 * every client that can reach the internet and checks every request, redirects
 * included, so nothing that forgets the pre-check gets through.
 *
 * "Wake my PC" sends a tiny signal on the home Wi-Fi only and stays allowed. It
 * cannot control other apps: a web link opens in the browser, and the Clock app
 * and Android's own speech are separate programs.
 */
object PhoneOffline {

    /** What wants the internet. Only the ones the owner taps may be allowed once. */
    enum class Use(val words: String, val mayAllowOnce: Boolean) {
        CLOUD("the free cloud", false),
        MODEL_DOWNLOAD("this one download", true),
        UPDATE("this one update check or download", true),
    }

    /** The owner's one yes, for one job of one kind. Made only by their tap. */
    class Pass(val use: Use)

    /** May a request for [use] go? With Offline off, yes; on, only with a [Pass] for that same kind. */
    fun allows(offlineOn: Boolean, use: Use, pass: Pass?): Boolean =
        !offlineOn || (use.mayAllowOnce && pass?.use == use)

    /** What a request refused by the guard ends with; its message is plain words. */
    class Refused(use: Use) : IOException(PhoneOfflineWords.refused(use))

    /** The one stored choice, on this phone only. Off unless the owner turns it on. */
    class Settings(private val store: LocalAiFlagStore) {
        val on: Boolean get() = store.readBoolean(KEY, DEFAULT)
        fun setOn(value: Boolean) = store.writeBoolean(KEY, value)

        companion object {
            const val KEY = "phone_offline"
            const val DEFAULT = false
        }
    }
}

/** Every word the Offline switch shows. */
object PhoneOfflineWords {
    const val TITLE = "Offline"
    const val SWITCH = "Offline: Atlas uses no internet from this phone"
    const val SWITCH_ON = "On. The free cloud, model downloads and update checks are blocked."
    const val SWITCH_OFF = "Off. Atlas uses the internet only for the things you turn on."
    const val STILL_WORKS =
        "Still works: talking to your own PC over your private network, and \"Wake my PC\" on your home Wi-Fi."
    const val CANNOT_CONTROL =
        "It can't control other apps: a web link opens in your browser, and the Clock app and Android's " +
            "own speech are separate programs."
    const val UPDATES =
        "While it is on, Atlas does not check for app updates by itself. Tap \"Check now\" to allow one check."

    const val ASK_TITLE = "Offline is on"
    fun ask(use: PhoneOffline.Use): String = "Offline is on. Allow ${use.words}? The yes covers it only."
    const val ALLOW_ONCE = "Allow this once"
    const val NOT_NOW = "Not now"

    fun refused(use: PhoneOffline.Use): String =
        "Offline is on, so Atlas did not use the internet for ${use.words}."
    const val CHECK_SKIPPED = "Offline is on on this phone, so Atlas did not check."

    const val SAID_ON = "Offline is on. Atlas won't use the internet from this phone unless you allow it."
    const val SAID_OFF = "Offline is off. Atlas may use the internet for the things you have turned on."
    fun stateLine(on: Boolean): String = if (on) SWITCH_ON else SWITCH_OFF
}

/** "turn on phone offline" and the rest: THIS phone's switch, never sent to the PC. */
object PhoneOfflineCommand {

    enum class Change { ON, OFF, ASK }

    // Always names the phone: the PC has its own offline mode, and a bare
    // "turn on offline mode" is the owner's words for THAT one.
    private val NAMES = listOf(
        "phone offline", "the phone offline", "phone offline mode", "offline on this phone",
        "offline on my phone", "this phone's offline switch", "the phone's offline switch",
        "the phones offline switch", "offline mode on this phone", "offline mode on my phone",
    )

    private val PHRASES: Map<String, Change> = buildMap {
        for (n in NAMES) {
            put("turn on $n", Change.ON); put("switch on $n", Change.ON); put("turn $n on", Change.ON)
            put("turn off $n", Change.OFF); put("switch off $n", Change.OFF); put("turn $n off", Change.OFF)
            put("is $n on", Change.ASK); put("is $n off", Change.ASK)
        }
        put("go offline on this phone", Change.ON); put("go offline on my phone", Change.ON)
        put("put this phone offline", Change.ON); put("put my phone offline", Change.ON)
    }

    fun command(text: String?): Change? {
        val said = text.orEmpty().trim().trimEnd('.', '?', '!').trim().lowercase()
            .replace('\u2019', '\'').replace(Regex("\\s+"), " ")
        if (said.isEmpty()) return null
        return PHRASES[said]
    }
}
