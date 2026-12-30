package com.jarvis.client.data

/**
 * Managing the saved commands ([AppCommands]) by typing or saying it (2026-12-26:
 * the owner asked to change these features by chat, Atlas Live and settings).
 * Pure, so `AppCommandWordsTest` checks it without a phone.
 *
 * Only the owner's own typed or spoken words reach this, and the phone answers
 * by itself: nothing is sent to the PC or a model. Saving a command runs
 * nothing (each run still raises a card). Adding an app to the list is left to
 * Settings on purpose: that is what lets Atlas act in it at all.
 */
object AppCommandWords {

    sealed interface Asked {
        data object ListThem : Asked
        data class Remove(val phrase: String) : Asked
        /** [press] or [shortcut] (the shortcut's name) is set; the other is "". */
        data class Add(val phrase: String, val app: String, val press: String, val shortcut: String) : Asked
        data object IsItOn : Asked
        data class Switch(val on: Boolean) : Asked
    }

    private val LIST = Regex(
        "(?:(?:what are|what's|whats|show|show me|list|read me|tell me) )?(?:all )?my (?:voice |saved )?commands" +
            "|what (?:voice |saved )?commands do i have",
    )
    private val REMOVE = Regex(
        "(?:forget|remove|delete) (?:the |my )?(?:voice |saved )?command(?: called)? (.+)",
    )
    private const val WHEN = "(?:(?:add|save|make) (?:a |the )?(?:voice |new )?command[:,]? )?when(?:ever)? i say "
    private val SHORTCUT = Regex(
        "$WHEN(.+?),? (?:then )?(?:use|run|start) (?:the )?(.+?) shortcut in (.+)",
    )
    private val PRESS_THEN_APP = Regex("$WHEN(.+?),? (?:then )?(?:press|tap) (.+?) in (.+)")
    private val OPEN_AND_PRESS = Regex(
        "$WHEN(.+?),? (?:then )?open (.+?),? (?:and |then )+(?:press|tap) (.+)",
    )
    private val SWITCH = Regex("(?:turn|switch) (on|off) (?:phone )?app control|(?:turn|switch) (?:phone )?app control (on|off)")
    private val IS_ON = Regex("is (?:phone )?app control (?:turned |switched )?on")

    /** What the sentence asks, or null for anything else. The whole sentence must fit. */
    fun parse(text: String?): Asked? {
        val said = text.orEmpty().trim().replace(Regex("\\s+"), " ")
        if (said.isEmpty()) return null
        // Matched in lower case; the words kept are cut from the sentence as said.
        val body = said.trimEnd('.', '!', '?', ' ')
        val low = body.lowercase()
        val lead = AppControlCommand.LEAD.find(low)?.value?.length ?: 0
        val rest = low.substring(lead)
        fun original(range: IntRange) = body.substring(lead + range.first, lead + range.last + 1)
        fun clean(range: IntRange) = original(range).trim().trim('"', '\'', '“', '”').trim()

        if (LIST.matches(rest)) return Asked.ListThem
        if (IS_ON.matches(rest)) return Asked.IsItOn
        SWITCH.matchEntire(rest)?.let { m ->
            val word = m.groups[1]?.value ?: m.groups[2]?.value
            return Asked.Switch(word == "on")
        }
        REMOVE.matchEntire(rest)?.let { return Asked.Remove(clean(it.groups[1]!!.range)) }
        SHORTCUT.matchEntire(rest)?.let {
            return Asked.Add(clean(it.groups[1]!!.range), clean(it.groups[3]!!.range), "", clean(it.groups[2]!!.range))
        }
        OPEN_AND_PRESS.matchEntire(rest)?.let {
            return Asked.Add(clean(it.groups[1]!!.range), clean(it.groups[2]!!.range), clean(it.groups[3]!!.range), "")
        }
        PRESS_THEN_APP.matchEntire(rest)?.let {
            return Asked.Add(clean(it.groups[1]!!.range), clean(it.groups[3]!!.range), clean(it.groups[2]!!.range), "")
        }
        return null
    }

    /** The listed app with this name ("Merlin", "the Merlin app"), or null. */
    fun appNamed(name: String, allowed: List<AppControl.AppEntry>): AppControl.AppEntry? {
        val want = AppCommands.key(name).removePrefix("the ").removeSuffix(" app").trim()
        return allowed.firstOrNull { AppCommands.key(it.label) == want }
    }

    fun listed(commands: List<AppCommands.Command>, apps: Map<String, String>): String =
        if (commands.isEmpty()) {
            "You have no saved commands. Say \"when I say ..., press ... in ...\" to add one."
        } else {
            "Your commands:\n" + commands.joinToString("\n") {
                "\"${it.phrase}\": ${AppCommands.summary(it, apps[it.packageName] ?: it.packageName)}"
            }
        }

    fun saved(command: AppCommands.Command, app: String): String =
        "Saved. When you say \"${command.phrase}\": ${AppCommands.summary(command, app)}. " +
            "Say \"forget the command ${command.phrase}\" to remove it."

    fun removed(phrase: String): String = "Removed the command \"$phrase\"."

    fun noSuch(phrase: String): String = "You have no command \"$phrase\", so nothing was removed."

    fun notListed(app: String): String =
        "$app is not on your app list, so nothing was saved. Add it in Settings, App control first."

    fun noShortcut(shortcut: String, app: String): String =
        "Atlas found no \"$shortcut\" shortcut in $app, so nothing was saved. Shortcuts need Atlas " +
            "to be your phone's assistant."

    const val SWITCHED_ON =
        "App control is on. Android's own Accessibility switch must be on too, and every step still " +
            "asks you first. Tapping and typing also need the PC's switch: say \"turn on app control " +
            "on the PC\"."
    const val SWITCHED_OFF = "App control is off. Atlas cannot act in your apps."
    const val IS_ON_YES = "App control is on. Every step asks you first."
    const val IS_ON_NO = "App control is off."
}
