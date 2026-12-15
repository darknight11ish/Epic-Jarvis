package com.jarvis.client

/**
 * What an NFC tag or an automation app (Tasker, MacroDroid, Automate) can
 * make Atlas do on this phone (2026-12-12). Pure, so `AtlasTriggersTest`
 * checks it without a phone.
 *
 * ONE SHORT LIST, AND ONLY SAFE THINGS. Each entry is something the app's own
 * shortcuts, widget or notifications already do: open a screen, open the
 * microphone, or ask one of the two fixed read-only questions
 * ([AppShortcuts]). None of them approves, sends, changes a setting or
 * passes on any words, so a stranger's tag can do no more than open the app.
 * Everything still waits behind App lock (MainActivity unlocks first), and
 * Live opens its screen only: starting it needs this app's own proof
 * (InternalLaunch), which no tag or other app has.
 *
 * NFC: a tag holding the address `atlas://do/<name>` (written with any NFC
 * writer app) opens Atlas and does that one thing. A tag with any other
 * address under `atlas://` does nothing and says so ([UNKNOWN]). Atlas reads
 * nothing else from the tag.
 *
 * AUTOMATION APPS: send an intent to `com.jarvis.client/.MainActivity` with
 * one of the action strings in [ACTIONS] (the same ones the shortcuts and the
 * widget already use). No web page can fire these: there is no browser link
 * form on purpose. These names are a promise to the
 * owner's automations: `AtlasTriggersTest` pins them, so renaming one is a
 * failing test, not a silently broken routine (docs/PHONE-NFC-AND-AUTOMATION.md).
 */
object AtlasTriggers {
    const val SCHEME = "atlas"
    const val HOST = "do"

    /** Name -> the app's own action string, in the order the help page lists them. */
    val ACTIONS: Map<String, String> = linkedMapOf(
        "talk" to MainActivity.ACTION_START_VOICE,
        "live" to MainActivity.ACTION_OPEN_LIVE,
        "note" to MainActivity.ACTION_QUICK_NOTE,
        "brief" to AppShortcuts.ACTION_ASK_BRIEF,
        "missed" to AppShortcuts.ACTION_ASK_MISSED,
        "calendar" to MainActivity.ACTION_OPEN_CALENDAR,
        "work" to MainActivity.ACTION_OPEN_WORK,
    )

    /** What each one does, in plain words, for the help page and the toast. */
    val WORDS: Map<String, String> = linkedMapOf(
        "talk" to "Opens Atlas listening, as if you pressed the microphone.",
        "live" to "Opens the Atlas Live screen. You press Start.",
        "note" to "Opens Atlas with the quick-note box ready.",
        "brief" to "Asks Atlas \"Brief me now.\"",
        "missed" to "Asks Atlas \"What did I miss?\"",
        "calendar" to "Opens your calendar in Atlas.",
        "work" to "Opens Atlas's Work list (background jobs).",
    )

    const val UNKNOWN = "That tag isn't one Atlas knows, so nothing happened."

    private val SHAPE = Regex("^atlas://do/([a-z]{1,20})/?$")

    /** The trigger's name in `atlas://do/<name>`, or null for any other address. */
    fun nameOf(address: String?): String? {
        val a = address?.trim()?.lowercase() ?: return null
        val name = SHAPE.matchEntire(a)?.groupValues?.get(1) ?: return null
        return name.takeIf { it in ACTIONS }
    }

    /** The app action an address asks for, or null when it is not on [ACTIONS]. */
    fun actionFor(address: String?): String? = nameOf(address)?.let { ACTIONS[it] }

    /** The address a tag should hold for [name]. */
    fun addressOf(name: String): String = "$SCHEME://$HOST/$name"
}
