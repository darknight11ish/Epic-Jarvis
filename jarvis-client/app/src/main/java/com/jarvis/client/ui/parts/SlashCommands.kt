package com.jarvis.client.ui.parts

/**
 * Typing "/" in the chat box lists shortcuts (the owner, 2026-12-30). Tapping
 * one puts the start of an ordinary sentence in the box; nothing is sent until
 * he presses Send, so it goes the same way as typed words.
 *
 * The PC's copy of this list is jarvis-desktop/src/slash-commands.js;
 * backend/test_slash_shortcuts.py keeps the two the same. The PC's "/find" is
 * not here: the phone has no "Find anything".
 */
object SlashCommands {
    data class Shortcut(val command: String, val label: String, val text: String)

    val ALL: List<Shortcut> = listOf(
        Shortcut("/remind", "Set a reminder", "remind me to "),
        Shortcut("/timer", "Start a timer", "set a timer for "),
        Shortcut("/alarm", "Set an alarm", "set an alarm for "),
        Shortcut("/note", "Write a note", "make a note: "),
        Shortcut("/reminders", "Show my reminders", "what reminders do I have"),
        Shortcut("/shopping", "Show my shopping list", "what's on my shopping list"),
        Shortcut("/focus", "Start a focus session", "start a focus session for 25 minutes"),
        Shortcut("/briefing", "Give me my briefing", "briefing"),
        Shortcut("/weather", "Check the weather", "what's the weather"),
        Shortcut("/help", "What Atlas can do", "what can you do"),
    )

    private val TYPED = Regex("/[a-z]*")

    /** The shortcuts to show for what is in the box; none for ordinary words. */
    fun matches(draft: String): List<Shortcut> {
        val typed = draft.lowercase()
        return if (TYPED.matches(typed)) ALL.filter { it.command.startsWith(typed) } else emptyList()
    }
}
