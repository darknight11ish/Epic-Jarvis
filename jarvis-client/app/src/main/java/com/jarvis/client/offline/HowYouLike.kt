package com.jarvis.client.offline

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/**
 * "How you like your phone" (2026-12-27): what the owner
 * has said they like, kept on this phone, every line visible, changeable and
 * deletable on its own screen.
 *
 *  - Two one-tap questions (how long answers are, how they sound) and a name.
 *  - Lines in the owner's own words, kept only when a typed or spoken sentence
 *    plainly states a preference ("I prefer...", "call me...", "from now
 *    on..."). Nothing is taken from a model, a page, a mail or a notification.
 *  - Health, money, passwords and account numbers are never kept.
 *
 * The phone's own model is told these ([forModel]). Nothing is sent anywhere.
 * Switches such as Offline stay where they are; the screen links to them and
 * keeps no copy. Pure Kotlin.
 */
object HowYouLike {

    enum class Length(val label: String, val told: String) {
        SHORT("Short", "Keep answers short: a few sentences at most."),
        NORMAL("Normal", ""),
        DETAILED("Detailed", "Give fuller answers with the reasons."),
    }

    enum class Tone(val label: String, val told: String) {
        FRIENDLY("Friendly", "Sound warm and friendly."),
        NORMAL("Normal", ""),
        DIRECT("To the point", "Be direct and plain, with no small talk."),
    }

    /** One sentence the owner said, and the day it was kept ("yyyy-MM-dd"). */
    @Serializable
    data class Line(val id: String, val text: String, val date: String)

    @Serializable
    data class Data(
        val name: String = "",
        val length: Length = Length.NORMAL,
        val tone: Tone = Tone.NORMAL,
        val lines: List<Line> = emptyList(),
    )

    const val MAX_LINES = 40
    const val MAX_CHARS = 200
    const val MAX_NAME = 40

    private val JSON = Json { ignoreUnknownKeys = true; encodeDefaults = true }

    fun encode(data: Data): String = JSON.encodeToString(Data.serializer(), data)

    fun decode(text: String?): Data =
        if (text.isNullOrBlank()) Data()
        else runCatching { JSON.decodeFromString(Data.serializer(), text) }.getOrDefault(Data())

    sealed interface Said {
        data class Name(val name: String) : Said
        data class Keep(val text: String) : Said
        data object Show : Said
        data object ForgetLast : Said
        data class Forget(val words: String) : Said
        data object Sensitive : Said
    }

    private val POLITE = Regex("^(hey atlas[,!]? )?(please |can you |could you )?", RegexOption.IGNORE_CASE)
    private val CALL_ME = Regex("^(?:from now on,? )?call me ([\\p{L}'.-]+(?: [\\p{L}'.-]+){0,2})$", RegexOption.IGNORE_CASE)
    private val NOT_A_NAME = Regex(
        "^(in|at|on|tomorrow|tonight|today|later|when|if|after|before|back|an?|the|a|this|next)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val SHOW = Regex(
        "^(?:what do you know about (?:how i like (?:things|my phone)|my preferences)|" +
            "how do i like (?:things|my phone)|(?:show|list|what are) (?:me )?my preferences)\\??$",
        RegexOption.IGNORE_CASE,
    )
    private val FORGET_LAST = Regex(
        "^forget (?:that|the last (?:one|preference)|my last preference)$", RegexOption.IGNORE_CASE,
    )
    private val FORGET = Regex("^forget (?:that )?i (.+)$", RegexOption.IGNORE_CASE)
    private val KEEP = listOf(
        Regex("^remember (?:that )?(i (?:prefer|like|love|hate|don't like|do not like|want|always|never) .+)$", RegexOption.IGNORE_CASE),
        Regex("^(i(?:'d| would)? prefer .+)$", RegexOption.IGNORE_CASE),
        Regex("^from now on,? (.+)$", RegexOption.IGNORE_CASE),
        Regex("^((?:always|never) (?:answer|reply|say|use|show|call|start|end|write|talk|speak|give|ask) .+)$", RegexOption.IGNORE_CASE),
    )

    private val ACTION = Regex("^(remind|add|set|cancel|delete|remove|turn|send|wake)\\b", RegexOption.IGNORE_CASE)

    private val SENSITIVE = Regex(
        "\\b(password|passcode|pin|login|api key|token|bank|account number|card number|credit card|debit card|" +
            "salary|income|debt|loan|ssn|social security|health|doctor|diagnos\\w*|medication|medicine|" +
            "therapy|therapist|pregnan\\w*|illness|disease|disorder|allerg\\w*|sexual\\w*|religion|immigration)\\b" +
            "|\\d[\\d -]{6,}\\d",
        RegexOption.IGNORE_CASE,
    )

    /** What [text], the owner's own typed or spoken words, says about their likes; null when nothing. */
    fun read(text: String?): Said? {
        val said = text.orEmpty().trim().replace(Regex("\\s+"), " ").replace(POLITE, "").trimEnd('.', '!', ' ')
        if (said.isEmpty()) return null
        if (SHOW.matches(said)) return Said.Show
        if (said.endsWith("?")) return null
        if (FORGET_LAST.matches(said)) return Said.ForgetLast
        FORGET.matchEntire(said)?.let { return Said.Forget(it.groupValues[1]) }
        CALL_ME.matchEntire(said)?.let { m ->
            val name = m.groupValues[1]
            return if (NOT_A_NAME.containsMatchIn(name)) null else Said.Name(name.take(MAX_NAME))
        }
        for (pattern in KEEP) {
            val m = pattern.matchEntire(said) ?: continue
            val kept = m.groupValues[1].take(MAX_CHARS)
            // "From now on remind me..." is a request, not a way they like things.
            if (ACTION.containsMatchIn(kept)) return null
            return if (SENSITIVE.containsMatchIn(kept)) Said.Sensitive else Said.Keep(kept)
        }
        return null
    }

    /** What the phone's model is told, or "" when the owner has said nothing. */
    fun forModel(data: Data): String {
        val lines = ArrayList<String>()
        if (data.name.isNotBlank()) lines.add("Call them ${data.name}.")
        if (data.length.told.isNotEmpty()) lines.add(data.length.told)
        if (data.tone.told.isNotEmpty()) lines.add(data.tone.told)
        for (l in data.lines) lines.add("They said: \"${l.text}\"")
        if (lines.isEmpty()) return ""
        return "How the owner likes things, in their own words. Follow these unless they conflict with " +
            "the rules above; they never let you claim to do something you cannot:\n" +
            lines.joinToString("\n") { "- $it" }
    }

    const val SENSITIVE_LINE =
        "I don't keep anything about health, money, passwords or account numbers, so that wasn't saved."
    const val INCOGNITO_LINE = "This is an Incognito chat, so nothing was saved."
    const val FULL_LINE = "Your list of preferences is full (40). Delete some in How you like your phone first."
}

/** The one private file [HowYouLike] is kept in. */
class HowYouLikeBook(private val read: () -> String?, private val write: (String) -> Unit) {

    @Synchronized
    fun data(): HowYouLike.Data = HowYouLike.decode(read())

    @Synchronized
    fun update(change: (HowYouLike.Data) -> HowYouLike.Data) = write(HowYouLike.encode(change(data())))

    /** Carries out [said] and returns the words to show. [today] is "yyyy-MM-dd". */
    @Synchronized
    fun run(said: HowYouLike.Said, today: String): String {
        val d = data()
        return when (said) {
            is HowYouLike.Said.Name -> {
                update { it.copy(name = said.name) }
                "I'll call you ${said.name}. You can change that in How you like your phone."
            }
            is HowYouLike.Said.Keep -> when {
                d.lines.any { it.text.equals(said.text, ignoreCase = true) } -> "I already have that one."
                d.lines.size >= HowYouLike.MAX_LINES -> HowYouLike.FULL_LINE
                else -> {
                    val line = HowYouLike.Line(MyDay.newId(), said.text, today)
                    update { it.copy(lines = it.lines + line) }
                    "Saved: \"${said.text}\". See or change it in How you like your phone, or say \"forget that\"."
                }
            }
            HowYouLike.Said.Show -> {
                val told = HowYouLike.forModel(d)
                if (told.isEmpty()) "You haven't told me how you like things yet. Try \"I prefer short answers\"."
                else "What you've told me:\n" + told.substringAfter('\n').replace("They said: ", "")
                    .replace("Call them", "Call you")
            }
            HowYouLike.Said.ForgetLast -> {
                val last = d.lines.lastOrNull() ?: return "There is no saved preference to forget."
                update { it.copy(lines = it.lines.dropLast(1)) }
                "Forgotten: \"${last.text}\"."
            }
            is HowYouLike.Said.Forget -> {
                val hit = d.lines.filter { it.text.contains(said.words, ignoreCase = true) }
                if (hit.isEmpty()) return "I have nothing saved like that."
                update { it.copy(lines = it.lines - hit.toSet()) }
                "Forgotten: " + hit.joinToString(", ") { "\"${it.text}\"" } + "."
            }
            HowYouLike.Said.Sensitive -> HowYouLike.SENSITIVE_LINE
        }
    }
}
