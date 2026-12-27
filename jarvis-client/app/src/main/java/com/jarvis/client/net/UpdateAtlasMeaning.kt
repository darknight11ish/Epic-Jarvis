package com.jarvis.client.net

/**
 * What "update Atlas" means when it is said on the phone without naming a
 * device (the owner's answer of 2026-12-26: "All, ask by default").
 *
 * Three choices, kept on this phone and changed in Settings or by saying so:
 *  - [Mode.ASK] (the default): Atlas asks whether you mean this phone, the PC
 *    or both, and nothing is started until you say which.
 *  - [Mode.BOTH]: the PC's ONE approval card is raised (the same request the
 *    "Update Atlas" plate sends), and this phone's own updater runs, which
 *    still ends at Android's own install prompt.
 *  - [Mode.PC]: the words go to the PC as before, which raises its card.
 *
 * Words that name a device are never re-read: "update my phone" is
 * [PhoneAppUpdate], "update my PC" goes to the PC, and "update both" or
 * "update everything" always means both, whatever the setting says.
 *
 * ONLY THE OWNER'S OWN WORDS reach this, like [PhoneAppUpdate]: the chat box,
 * the Live box and the owner's own speech. Pure Kotlin, so
 * `UpdateAtlasMeaningTest` runs it on a JVM.
 */
object UpdateAtlasMeaning {
    enum class Mode(val key: String, val label: String, val detail: String) {
        ASK("ask", "Ask me", "Atlas asks whether you mean this phone, the PC or both."),
        BOTH("both", "Update both", "The PC's approval card, and this phone's own update."),
        PC("pc", "PC only", "Only Atlas on the PC, after its approval card."),
        ;

        companion object {
            val DEFAULT = ASK

            fun of(key: String?): Mode = entries.firstOrNull { it.key == key } ?: DEFAULT
        }
    }

    /** What to do with the sentence. [NotOurs] sends it on as before. */
    sealed interface Route {
        data object NotOurs : Route
        data class Ask(val line: String) : Route
        data object Both : Route
    }

    /** "update Atlas" and the ways of saying it that name no device. */
    private val UNNAMED = Regex(
        "(?:update|upgrade)(?: (?:atlas|jarvis|yourself|the app|the atlas app|atlas app))?" +
            "(?: to the (?:latest|newest)(?: version)?)?" +
            "|(?:install|get|download) the (?:latest|newest)(?: (?:atlas|version|update))?",
    )

    /** Words that already mean both devices. */
    private val BOTH_NAMED = Regex(
        "(?:update|upgrade) (?:both|everything|all|it all|atlas everywhere)" +
            "|(?:update|upgrade) (?:atlas )?on both(?: devices)?" +
            "|(?:update|upgrade) (?:(?:my|the) )?(?:phone and (?:(?:my|the) )?(?:pc|computer)" +
            "|(?:pc|computer) and (?:(?:my|the) )?phone)",
    )

    /** "when I say update atlas, ask me" and the like: changes the setting. */
    private val SET = Regex(
        "(?:when i say|if i say|for) update atlas,? (?:just )?(?:ask me(?: which)?|update both|" +
            "update (?:the )?pc(?: only)?|only update (?:the )?pc)" +
            "|(?:make|set) update atlas (?:to )?(?:ask me|ask|both|update both|pc only|the pc only)",
    )

    private fun clean(text: String?): String? {
        var s = text?.trim()?.lowercase() ?: return null
        s = s.trimEnd('.', '!', '?').trim().replace(Regex("\\s+"), " ")
        s = s.removePrefix("hey atlas").trimStart(',', ' ')
        s = s.removePrefix("atlas,").trimStart(' ')
        s = s.removePrefix("please ").removePrefix("can you ").removePrefix("could you ")
        s = s.removeSuffix(" please").removeSuffix(",").removeSuffix(" now").removeSuffix(" for me")
        return s.trim()
    }

    const val ASK_LINE =
        "Do you mean this phone, the PC, or both? Say \"update my phone\", \"update my PC\" " +
            "or \"update both\". Nothing was started. You can choose what \"update Atlas\" does " +
            "under Settings, Updates."

    fun route(text: String?, mode: Mode): Route {
        val s = clean(text) ?: return Route.NotOurs
        if (BOTH_NAMED.matches(s)) return Route.Both
        if (!UNNAMED.matches(s)) return Route.NotOurs
        return when (mode) {
            Mode.ASK -> Route.Ask(ASK_LINE)
            Mode.BOTH -> Route.Both
            Mode.PC -> Route.NotOurs
        }
    }

    /** The setting the sentence asks for, or null when it asks for none. */
    fun setting(text: String?): Mode? {
        val s = clean(text) ?: return null
        if (!SET.matches(s)) return null
        return when {
            "both" in s -> Mode.BOTH
            "pc" in s -> Mode.PC
            else -> Mode.ASK
        }
    }

    fun setLine(mode: Mode): String = when (mode) {
        Mode.ASK -> "Done. When you say \"update Atlas\" here, I will ask whether you mean this phone, the PC or both."
        Mode.BOTH -> "Done. When you say \"update Atlas\" here, I will raise the PC's approval card and update this phone too."
        Mode.PC -> "Done. When you say \"update Atlas\" here, I will update only Atlas on the PC, after its approval card."
    }

    /** The PC's answer and the phone's progress, in one reply under one question. */
    fun bothLead(pcLine: String): String = "PC: ${pcLine.trim()} This phone: "
}
