package com.jarvis.client.voice

/**
 * "Listen while my PC is off": this phone's own switch, changed by a typed or
 * SPOKEN sentence (the owner's answer of 2026-12-13: "Hey Atlas on the phone
 * with the PC off: yes", and "make this a setting too").
 *
 * The switch ([com.jarvis.client.data.ClientSettings.wakeAway], ON by default)
 * lets "Listen on this phone" start while the PC cannot be reached, as long as
 * "Hey Atlas" was ON the last time the PC answered ([WakeRules.mayStart]).
 * Nothing is sent while the PC is away ([WakeRules.mayPost]), so it changes
 * when the microphone may run, never what leaves the phone.
 *
 * WHY THE PHONE ANSWERS THESE ITSELF: the same reason as [ReadMemoriesCommand].
 * The setting is this phone's own preference, so the PC cannot change it and
 * the model has no tool for it - and a sentence about listening while the PC
 * is off must work while the PC is off. The same parser is called from the
 * typed box and from a spoken/Live turn; a model ANSWER never goes through it.
 *
 * Whole sentences only, so an ordinary question is never taken. Pure Kotlin:
 * `WakeAwayCommandTest` runs it on a plain JVM.
 */
object WakeAwayCommand {

    enum class Change { ON, OFF, ASK }

    const val SAID_ON =
        "This phone can now start listening for \"Hey Atlas\" while your PC is off, as long " +
            "as it was on the last time your PC answered. Nothing is sent until your PC is back."
    const val SAID_OFF =
        "This phone now waits for your PC to answer before it starts listening for \"Hey " +
            "Atlas\". If it is already listening, it keeps going through a short outage and " +
            "sends nothing."

    fun stateLine(on: Boolean): String = if (on) {
        "Yes - this phone can start listening for \"Hey Atlas\" while your PC is off, and sends " +
            "nothing until it is back. Say \"don't listen while my PC is off\" to change that."
    } else {
        "No - this phone waits for your PC to answer before it starts listening. Say \"listen " +
            "while my PC is off\" to change that."
    }

    private val PCS = listOf("my pc", "the pc", "my computer", "the computer")
    private val WHEN = listOf("while", "when")

    /** Every whole sentence, built from a few patterns so the spellings stay in step. */
    private val PHRASES: Map<String, Change> = buildMap {
        for (pc in PCS) for (w in WHEN) {
            val off = "$w $pc is off"
            listOf(
                "listen $off", "keep listening $off", "start listening $off",
                "listen for hey atlas $off", "turn on listening $off",
                "turn on hey atlas $off", "let the phone listen $off",
                "let this phone listen $off", "listen even $off",
            ).forEach { put(it, Change.ON) }
            listOf(
                "dont listen $off", "don't listen $off", "do not listen $off",
                "stop listening $off", "turn off listening $off", "turn off hey atlas $off",
                "dont start listening $off", "don't start listening $off",
            ).forEach { put(it, Change.OFF) }
            listOf(
                "do you listen $off", "will you listen $off", "can you listen $off",
                "does the phone listen $off", "does this phone listen $off",
                "is listening $off on",
            ).forEach { put(it, Change.ASK) }
        }
    }

    private val WAKE = Regex("""^(hey\s+(atlas|jarvis)|atlas|jarvis)\s*[,:;-]?\s*""")

    /** The change one sentence asks for, or null when it is an ordinary question. */
    fun command(text: String?): Change? {
        val said = ReadMemoriesCommand.normalise(text?.replace('\u2019', '\''))
        if (said.isEmpty()) return null
        PHRASES[said]?.let { return it }
        val asked = said.replaceFirst(WAKE, "").trim()
        if (asked.isEmpty() || asked == said) return null
        return PHRASES[asked]
    }
}
