package com.jarvis.client.localai

/**
 * The phone's Local AI switch, changed by a typed or SPOKEN sentence (the
 * owner's ask of 2026-12-12: a new phone feature is adjustable "in Settings, by
 * chat and by Live").
 *
 * The switch itself is [LocalAiSettings] (Home -> More -> Local AI), and it
 * still ships OFF. This object is only the grammar for changing it from the
 * chat box or from Atlas Live:
 *
 *   "turn on the phone's model" / "turn on local ai"      -> ON, at once
 *   "turn off the phone's model" / "turn off local ai"    -> OFF, at once
 *   "is the phone's model on?" / "is local ai on?"        -> the state, in words
 *
 * WHY THE PHONE ANSWERS THESE ITSELF. The switch lives in this phone's own
 * preferences, not on the PC, so the PC cannot change it and the model has no
 * tool for it - sending the sentence on would get an invented success. The
 * same parser is called from the typed box (before anything is sent) and from
 * a spoken or Live turn, after the PC has written the words down; a model
 * ANSWER never goes through it, so a model can never turn the switch on.
 *
 * It also works while the PC cannot be reached at all: the typed box lets one
 * of these sentences through even when Send is otherwise greyed
 * ([PhoneLocalCommands.matches]), because "my PC is off, use the phone" is the
 * moment the owner most needs to say it.
 *
 * A miss is harmless: the words go to Atlas as an ordinary question, exactly as
 * before. A hijack is not, so the matches are whole sentences.
 *
 * Pure Kotlin, no Android types: `LocalAiCommandTest` runs it on a plain JVM.
 */
object LocalAiCommand {

    /** What the owner asked for, or that they asked about the state. */
    enum class Change { ON, OFF, ASK }

    /** Said after a real change to ON. */
    const val SAID_ON =
        "The model on this phone is on now. When your PC can't be reached, a typed question " +
            "goes to it instead, with no memory, files or tools, and nothing leaves this phone. " +
            "It needs a model file: if you have not added one yet, open Home, then More, then " +
            "Local AI, and tap Import a model."

    /** Said after a real change to OFF. */
    const val SAID_OFF =
        "The model on this phone is off now, and nothing is loaded on it. When your PC can't " +
            "be reached, Atlas will tell you so instead of answering on the phone."

    /** The state answer, in the switch's own words. */
    fun stateLine(on: Boolean): String = if (on) {
        "Yes - the model on this phone is on. It answers only when your PC can't be reached, " +
            "and only typed questions. Say \"turn off the phone's model\" to turn it off."
    } else {
        "No - the model on this phone is off, so every question waits for your PC. Say " +
            "\"turn on the phone's model\" to let this phone answer when your PC is off."
    }

    /** The things the switch is called, as a person says them. */
    private val NAMES = listOf(
        "the phone's model",
        "the phones model",
        "the phone model",
        "the model on this phone",
        "the model on my phone",
        "the model on the phone",
        "my phone's model",
        "the phone's ai",
        "the phones ai",
        "the phone ai",
        "local ai",
        "the local ai",
        "on-device ai",
        "on device ai",
        "the on-device model",
        "the on device model",
    )

    /** Every whole sentence that asks for a change, and what it asks for. */
    private val PHRASES: Map<String, Change> = buildMap {
        for (name in NAMES) {
            put("turn on $name", Change.ON)
            put("switch on $name", Change.ON)
            put("enable $name", Change.ON)
            put("turn $name on", Change.ON)
            put("turn off $name", Change.OFF)
            put("switch off $name", Change.OFF)
            put("disable $name", Change.OFF)
            put("turn $name off", Change.OFF)
            put("is $name on", Change.ASK)
            put("is $name off", Change.ASK)
            put("is $name turned on", Change.ASK)
        }
        put("use the phone's model when my pc is off", Change.ON)
        put("use the phone model when my pc is off", Change.ON)
        put("answer on my phone when my pc is off", Change.ON)
        put("answer on the phone when my pc is off", Change.ON)
        put("stop answering on my phone", Change.OFF)
        put("stop answering on the phone", Change.OFF)
        put("dont use the phone's model", Change.OFF)
        put("don't use the phone's model", Change.OFF)
        put("do not use the phone's model", Change.OFF)
    }

    /** "hey atlas" or "atlas" (or the old "jarvis"), with an optional separator, at the start. */
    private val WAKE = Regex("""^(hey\s+(atlas)|atlas)\s*[,:;-]?\s*""")

    /** A polite lead a person often puts first; taken off once. */
    private val POLITE = Regex("""^(please|can you|could you|would you)\s+""")

    private val WHITESPACE = Regex("""\s+""")

    /** Trailing punctuation stripped before matching. */
    private const val END_PUNCTUATION = "?!."

    /** Case, spacing, curly apostrophes and a last "?" / "!" / "." taken off; nothing inside. */
    fun normalise(text: String?): String = text.orEmpty()
        .trim()
        .lowercase()
        .replace('’', '\'')
        .replace(WHITESPACE, " ")
        .trimEnd { it in END_PUNCTUATION }
        .trim()

    /**
     * The change one sentence asks for, or null when it is an ordinary
     * question. A whole sentence only, optionally after "hey atlas"/"atlas"
     * and one polite lead ("please", "can you").
     */
    fun command(text: String?): Change? {
        var said = normalise(text)
        if (said.isEmpty()) return null
        PHRASES[said]?.let { return it }
        said = said.replaceFirst(WAKE, "").trim()
        PHRASES[said]?.let { return it }
        said = said.replaceFirst(POLITE, "").trimEnd { it in END_PUNCTUATION || it == ' ' }
        if (said.endsWith(" please")) said = said.removeSuffix(" please").trim()
        return PHRASES[said]
    }
}

/**
 * Every sentence the PHONE answers about its own switches, in one place, so the
 * typed box can ask "is this one of mine?" before deciding whether Send may be
 * pressed with the PC unreachable. Pure, so the rule is testable on a JVM.
 */
object PhoneLocalCommands {

    /** True when the phone itself answers [text], so nothing is sent to the PC. */
    fun matches(text: String?): Boolean =
        LocalAiCommand.command(text) != null ||
            // "How far is the download?": this phone's own, with the PC off too.
            com.jarvis.client.modeldl.DownloadStatus.kind(text).let {
                it == com.jarvis.client.modeldl.DownloadStatus.Kind.DOWNLOAD ||
                    it == com.jarvis.client.modeldl.DownloadStatus.Kind.DOWNLOAD_ALSO_PC
            } ||
            com.jarvis.client.offline.PhoneChatsCommand.command(text)?.let {
                // "search my chats" is the PC's to answer while there is one.
                it !is com.jarvis.client.offline.PhoneChatsCommand.Ask.Search || it.onlyPhone
            } == true ||
            com.jarvis.client.net.PhoneAppUpdate.matches(text) ||
            // Automations are kept and run on this phone only.
            com.jarvis.client.data.PhoneAutomationCommand.command(text) != null ||
            com.jarvis.client.data.PhoneAutomations.parse(text) { "" } != null ||
            com.jarvis.client.phonemodel.PhoneModelCommand.command(text) != null ||
            ConnectedHelpCommand.command(text) != null ||
            com.jarvis.client.voice.ReadMemoriesCommand.command(text) != null ||
            com.jarvis.client.data.NotificationDigestCommand.command(text) != null ||
            com.jarvis.client.data.PhoneExtrasCommand.command(text) != null ||
            com.jarvis.client.offline.PhoneToolsCommand.command(text) != null ||
            com.jarvis.client.cloud.CloudBackupCommand.command(text) != null ||
            (text != null && com.jarvis.client.offline.speech.PhoneSpeechCommand.parse(text) != null) ||
            // A timer, alarm, reminder or note: the phone does it itself while
            // the link is down (com.jarvis.client.offline.PhoneTools).
            com.jarvis.client.offline.PhoneTools.parse(text, java.time.LocalTime.now()) != null ||
            com.jarvis.client.offline.PhoneDayReminder.read(text, java.time.LocalDateTime.now()) != null
}
