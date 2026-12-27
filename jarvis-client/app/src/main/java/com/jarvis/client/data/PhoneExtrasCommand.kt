package com.jarvis.client.data

/**
 * Turning [PhoneExtras] on and off by typing or saying it (the owner wants
 * every setting reachable by chat and Atlas Live as well as Settings).
 *
 * Only the owner's own typed or spoken words reach this, and the phone answers
 * by itself: nothing is sent to the PC or a model, so a model can never flip
 * one of these. The whole sentence must fit, so an ordinary question is never
 * swallowed. Pure, so `PhoneExtrasTest` checks it without a phone.
 */
object PhoneExtrasCommand {

    enum class Change { ON, OFF, ASK }

    data class Asked(val switch: PhoneExtras.Switch, val change: Change)

    private val NAMES: List<Pair<PhoneExtras.Switch, String>> = listOf(
        PhoneExtras.Switch.PANEL to "(?:the )?(?:atlas |small |pop-?up )(?:panel|pop-?up)|(?:the )?pop-?up",
        PhoneExtras.Switch.PANEL_LISTEN to "(?:the )?panel listening|listening (?:as|when) the panel opens",
    )

    /** What the sentence asks, or null for anything else. */
    fun command(text: String?): Asked? {
        val said = text.orEmpty().trim().lowercase()
            .replace(Regex("\\s+"), " ")
            .trimEnd('.', '!', '?', ' ')
            .removePrefix("hey atlas, ").removePrefix("atlas, ")
            .removePrefix("please ").removeSuffix(" please")
        if (said.isEmpty()) return null
        for ((switch, name) in NAMES) {
            Regex("(?:turn|switch) (on|off) (?:$name)|(?:turn|switch) (?:$name) (on|off)")
                .matchEntire(said)?.let { m ->
                    val word = m.groups[1]?.value ?: m.groups[2]?.value
                    return Asked(switch, if (word == "on") Change.ON else Change.OFF)
                }
            if (Regex("is (?:$name) (?:turned |switched )?on").matches(said)) {
                return Asked(switch, Change.ASK)
            }
        }
        return null
    }

    /** The line shown or spoken back. [on] is how the switch stands afterwards. */
    fun line(switch: PhoneExtras.Switch, change: Change, on: Boolean): String {
        val name = switch.said.replaceFirstChar { it.uppercase() }
        return when {
            change == Change.ASK -> "$name is ${if (on) "on" else "off"}."
            on -> "$name is now on. ${onNote(switch)}".trim()
            else -> "$name is now off."
        }
    }

    private fun onNote(switch: PhoneExtras.Switch): String = when (switch) {
        PhoneExtras.Switch.PANEL ->
            "It works once Atlas is this phone's assistant (Settings, Reach Atlas from anywhere)."
        PhoneExtras.Switch.PANEL_LISTEN -> ""
    }
}
