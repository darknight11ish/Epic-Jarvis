package com.jarvis.client.cloud

/**
 * The cloud on a phone with no PC (2026-12-27): the owner's pick of letting
 * each person choose how much may be sent.
 *
 *  - OFF (where everyone starts): nothing is sent.
 *  - ASK: the phone answers. When it can't, or the person says "ask the
 *    cloud", a card shows the question and nothing goes without a tap.
 *  - FIRST: what the person TYPES goes to the cloud with no card, with the
 *    earlier cloud exchanges of the same chat. Turning it on takes a
 *    confirmation and the fingerprint check.
 *  - Cloud does tasks is NOT built: a phone alone has no approval cards, mail
 *    or files yet, so [Level] has no value for it.
 *
 * Every send still goes through [CloudPermit.check], so a private-looking
 * question stays on the phone at every level, and only the free services with
 * the person's own key are used ([CloudRoutes]). What Atlas keeps for them
 * (reminders, calendar, lists, preferences, notes) is never added to a send.
 *
 * Pure Kotlin, so `PhoneOnlyCloudTest` holds it on a plain JVM.
 */
object PhoneOnlyCloud {

    enum class Level(val label: String, val why: String) {
        OFF("Off", "Nothing is sent to any cloud."),
        ASK(
            "Ask each time",
            "The phone answers. If it can't, or you type \"ask the cloud\", a card shows your " +
                "question before anything is sent.",
        ),
        FIRST(
            "Cloud first",
            "What you type goes to Groq, then Cerebras, then OpenRouter (the ones you saved a key " +
                "for, until one answers) with no card, along with the earlier cloud messages " +
                "in the same chat. Messages that look private stay on the phone, but that check can " +
                "miss some. The talk button stays on the phone.",
        ),
    }

    /** Shown under the three levels; nothing to tap. */
    const val TASKS_NOT_BUILT =
        "Cloud does tasks: not built. It would need approval cards on the phone, and mail and files " +
            "a phone alone can't reach yet."

    const val TITLE = "Cloud help"
    const val HELP =
        "A cloud model is often faster and smarter than the phone's. It is not private: the " +
            "service sees what is sent, and it can't be taken back. These three are free services " +
            "with daily limits. Read their data terms before you save a key."

    /**
     * The services [CONFIRM] names. "Cloud first" may send to these and no
     * others, so a service added to [CloudRoutes] later is not covered by a yes
     * given before it: name it in [CONFIRM] and ask again.
     */
    val FIRST_NAMED: Set<String> = setOf("groq", "cerebras", "openrouter")

    const val CONFIRM =
        "Cloud first sends what you type with no card each time, with the earlier cloud messages in " +
            "the same chat. It goes to Groq, then Cerebras, then OpenRouter: the ones you saved a key " +
            "for, until one answers, so more than one may see it. " + CloudWords.OPENROUTER_PICKS +
            " It can't be taken back."
    const val CONFIRM_YES = "Turn on"
    const val OFFLINE_NOTE =
        "Phone offline is on, so nothing can be sent. To change that, type \"turn off phone offline\"."
    const val NO_KEY_NOTE = "Add a free key below, or nothing can be sent."

    const val NOW_OFF = "The cloud is off. Nothing is sent."
    const val NOW_ASK =
        "The cloud is on: ask each time. A card shows your question before anything is sent. " +
            "It needs a free key, in Local AI."
    /** "Turn on the free cloud" when it is already at cloud first: no card then. */
    const val ALREADY_FIRST =
        "The cloud is already on: cloud first. What you type goes with no card. To be asked each " +
            "time, choose that in Local AI."
    const val IS_OFF = "The cloud is off. Choose how much it is used in Local AI."
    const val NOTHING_TO_ASK = "Ask me something first, then type \"ask the cloud\"."
    const val INCOGNITO = "This is an Incognito chat, so nothing goes to the cloud."
    const val NOT_SENT = "Not sent."
    const val NO_ANSWER = "The cloud didn't answer just now (busy or out of free questions)."
    const val FELL_BACK = "The cloud didn't answer, so the phone is answering."

    fun stays(why: String) =
        "That question looks private (it mentions $why), so it stays on this phone."

    fun waiting() = "The card above the chat box asks whether to send this question to the free cloud."

    fun ask(question: String, routes: List<CloudRoute>): String = CloudWords.card(question, routes)

    fun answered(route: CloudRoute, withEarlier: Boolean, before: List<CloudRoute> = emptyList()): String =
        "(From ${route.company}'s free cloud. Not private: it saw your question" +
            (if (withEarlier) " and this chat's earlier cloud messages." else ".") +
            CloudWords.alsoSeen(before) + ")"

    /** Why nothing came back, when it is worth saying; otherwise the plain line. */
    fun noAnswer(result: PhoneCloudBackup.Result?): String {
        val line = (result as? PhoneCloudBackup.Result.NoAnswer)?.line
        return if (line in SAID_AS_IS) line.orEmpty() else NO_ANSWER
    }

    /** The notice at "Cloud first" when the phone answers instead. */
    fun fellBack(result: PhoneCloudBackup.Result?): String {
        val line = noAnswer(result)
        return if (line == NO_ANSWER) FELL_BACK else "$line The phone is answering."
    }

    private val SAID_AS_IS = setOf(CloudWords.NONE_KEEPS_NOTHING, CloudWords.SCREENSHOT, CloudWords.NOT_NAMED)

    // ------------------------------------------------------- what is sent ----

    /** One question and answer that already went to the cloud. */
    data class Turn(val question: String, val answer: String)

    const val MAX_TURNS = 6
    private const val MAX_ANSWER = 400
    private const val EARLIER = "Earlier in this chat:\n"
    private const val NOW = "\nNow answer this:\n"

    /**
     * The words to send for [question]: the newest earlier cloud exchanges that
     * fit, then the question, never longer than the one request allows. An
     * exchange the privacy check would refuse, or that holds screenshot words
     * ([fromScreenshot]), is left out, so it cannot stop the question itself.
     * With none left, just the question.
     */
    fun compose(question: String, earlier: List<Turn>, fromScreenshot: (String) -> Boolean): String {
        val q = CloudRequest.words(question)
        var room = CloudRequest.MAX_QUESTION_CHARS - q.length - EARLIER.length - NOW.length
        val kept = ArrayDeque<String>()
        for (turn in earlier.takeLast(MAX_TURNS).asReversed()) {
            val block = "Me: ${turn.question.trim()}\nYou: ${turn.answer.trim().take(MAX_ANSWER)}\n"
            if (CloudPrivacy.reason(block) != null || fromScreenshot(block)) continue
            if (block.length > room) break
            kept.addFirst(block)
            room -= block.length
        }
        return if (kept.isEmpty()) q else EARLIER + kept.joinToString("") + NOW + q
    }

    // ---------------------------------------------------------- sentences ----

    enum class Command { ASK_CLOUD, OFF }

    private val PHRASES: Map<String, Command> = buildMap {
        for (s in listOf("ask the cloud", "try the cloud", "send that to the cloud", "ask the free cloud")) {
            put(s, Command.ASK_CLOUD)
        }
        for (s in listOf("cloud off", "turn off the cloud", "turn the cloud off", "stop using the cloud")) {
            put(s, Command.OFF)
        }
    }

    fun command(text: String?): Command? {
        val said = text.orEmpty().trim().trimEnd('.', '?', '!').lowercase().replace(Regex("\\s+"), " ")
        return PHRASES[said.removePrefix("please ").removeSuffix(" please")]
    }
}

/** The chosen level, kept on the phone. Separate from the paired phone's "PC is off" switch. */
class PhoneOnlyCloudSettings(private val store: com.jarvis.client.localai.LocalAiFlagStore) {

    val level: PhoneOnlyCloud.Level
        get() = when {
            !store.readBoolean(KEY_ON, false) -> PhoneOnlyCloud.Level.OFF
            store.readBoolean(KEY_FIRST, false) -> PhoneOnlyCloud.Level.FIRST
            else -> PhoneOnlyCloud.Level.ASK
        }

    fun set(level: PhoneOnlyCloud.Level) {
        store.writeBoolean(KEY_FIRST, level == PhoneOnlyCloud.Level.FIRST)
        store.writeBoolean(KEY_ON, level != PhoneOnlyCloud.Level.OFF)
    }

    companion object {
        const val KEY_ON = "cloud_alone"
        const val KEY_FIRST = "cloud_alone_first"
    }
}
