package com.jarvis.client.ui

import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * The words and the destinations of the phone's Privacy page (the owner's
 * screen rework of 2026-12-30; the desktop's half is
 * `jarvis-desktop/src/privacy-page.js`).
 *
 * The page gathers the main privacy controls and links; its note says plainly
 * that it is not every record Atlas keeps on the PC. It adds no ability: a row
 * opens the place where that thing is already changed. Pure - no Android - so
 * `PrivacyPageTest` can hold every destination to a real screen and section on
 * a plain JVM.
 */
object PrivacyPage {

    /** One line: its name, and where pressing it goes. */
    data class Row(val id: String, val label: String, val screen: Screen, val section: String?)

    data class Card(val title: String, val rows: List<Row>)

    const val TITLE = "Privacy"
    const val SUBTITLE =
        "The main privacy controls: what may leave your PC, what Atlas remembers, " +
            "and what it may do."
    const val NOTE =
        "This page gathers the main privacy controls and links. It is not a complete list of " +
            "every record Atlas keeps on your PC: other records Atlas writes by itself are not " +
            "shown here. Nothing is changed on this page."

    /** The word on the right before a state is read, and when none can be. */
    const val OPEN = "Open"

    private fun settings(id: String, label: String, key: String) =
        Row(id, label, Screen.SETTINGS, key)

    val CARDS: List<Card> = listOf(
        Card(
            "What can leave your PC",
            listOf(
                settings("can-go-out", "What can go out", "reach"),
                // "What left this PC" is drawn with the Security row on the phone.
                settings("left-pc", "What left your PC", "security"),
                settings("web-search", "Web search", "web-search"),
            ),
        ),
        Card(
            "What Atlas remembers",
            listOf(
                settings("learning", "Learning from your words", "learning"),
                Row("history", "Chat history", Screen.HISTORY, "settings"),
                Row("forget", "Forget a time frame", Screen.BRAIN, "forget-range"),
            ),
        ),
        Card(
            "What Atlas may do",
            listOf(
                settings("access", "Access at a glance", "permissions"),
                settings("asks-first", "What asks first", "asks-first"),
                settings("reach", "What Atlas can reach", "reach"),
                settings("app-control", "App control", "app-control"),
            ),
        ),
        Card(
            "Locks and your copies",
            listOf(
                settings("protected", "Protected from Atlas", "protection"),
                Row("security", "Security", Screen.SECURITY, null),
                settings("backups", "Backups", "backup"),
            ),
        ),
    )

    /** [com.jarvis.client.ui.OpenPlace]'s id for this screen. */
    const val PLACE = "privacy"

    /** [PLACE] when the answer's route says `open_brain: "privacy"`, else null. */
    fun openFromRoute(header: String?): String? {
        if (header.isNullOrBlank()) return null
        val o = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }.getOrNull()
        return PLACE.takeIf { (o?.get("open_brain") as? JsonPrimitive)?.content == PLACE }
    }

    /** "On", "Off", or "Open" when the PC did not say. */
    fun switchWord(on: Boolean?): String = when (on) {
        true -> "On"
        false -> "Off"
        null -> OPEN
    }

    /** Learning and sensitive topics share one row: they are changed in one place. */
    fun learningWord(learning: Boolean?, sensitive: Boolean?): String = when (learning) {
        null -> OPEN
        false -> "Off"
        true -> if (sensitive == true) "On, sensitive too" else "On"
    }

    /** The chat history row, from the history list's `enabled` and `encrypted`. */
    fun historyWord(enabled: Boolean?, encrypted: Boolean?): String = when {
        enabled == null -> OPEN
        !enabled -> "Not kept"
        encrypted == true -> "Kept, encrypted"
        else -> "Kept"
    }
}
