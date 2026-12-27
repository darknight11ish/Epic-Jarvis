package com.jarvis.client.phonemodel

import com.jarvis.client.localai.LocalAiCommand

/** What the owner wants the phone's model to be good at. */
enum class Need { FAST, BEST, SMALL }

/** The two places the phone's model answers, so each can have its own model. */
enum class Purpose(val words: String) {
    /** When the PC can't be reached (and on a phone with no PC at all). */
    EVERYDAY("when your PC is off"),

    /** The short answer while the PC is slow (Local AI, "Quick answers"). */
    QUICK("for quick answers"),
}

/** A model named by the way the owner talks about it: a need ("the quick one") or a name ("gemma"). */
data class Which(val need: Need? = null, val name: String? = null)

/**
 * Whole sentences about the model ON THIS PHONE: choosing one, downloading a
 * recommended one, testing its speed, and keeping several for different jobs
 * (the owner's ask of 2026-12-27).
 *
 * Read only from the owner's own typed or spoken words, never from a model's
 * answer, so a model can never start any of it. Anything that names the PC, or
 * says nothing about a phone or a local model, is left for the PC as before.
 * A sentence that could mean either is marked [Device.UNCLEAR] and the phone
 * asks which one was meant.
 *
 * Pure Kotlin: `PhoneModelCommandTest` runs it on a plain JVM.
 */
object PhoneModelCommand {

    /** Which computer's model the sentence is about. */
    enum class Device { PHONE, UNCLEAR }

    sealed interface Ask {
        val device: Device

        /** "Help me choose a model for my phone." */
        data class Choose(val need: Need?, override val device: Device) : Ask

        /** "Download the quick one." [which] null means "the one that suits this phone best". */
        data class Download(val which: Which?, override val device: Device) : Ask

        /** "Test my phone model." [which] null means every model on the phone. */
        data class Benchmark(val which: Which?, override val device: Device) : Ask

        /** "What models are on my phone?" */
        data class ListModels(override val device: Device) : Ask

        /** "Use the small model for quick answers." Always this phone: the PC has no such jobs. */
        data class Assign(val which: Which, val purpose: Purpose) : Ask {
            override val device: Device get() = Device.PHONE
        }
    }

    /** The owner's answer to "your phone or your PC?". */
    enum class DeviceReply { PHONE, PC }

    private val WAKE = Regex("""^(hey\s+(atlas|jarvis)|atlas|jarvis)\s*[,:;-]?\s*""")
    private val POLITE = Regex("""^(please|can you|could you|would you|will you|can atlas|could atlas|i want you to|i'd like you to|go ahead and|ok|okay)\s+""")

    /** "... based on my needs, hardware and storage": the phone weighs all three anyway. */
    private val BASED_ON = Regex(""" based on .*$""")

    /** Lower case, no wake word, no polite words at either end, no closing punctuation. */
    internal fun tidy(text: String?): String {
        var said = LocalAiCommand.normalise(text).replace(",", "").replace(WAKE, "")
        while (true) {
            val next = said.replaceFirst(POLITE, "").removeSuffix(" please").removeSuffix(" for me").trim()
            if (next == said) return said
            said = next
        }
    }

    private const val MY = "(?:my|the|this|your)"
    private val PC = Regex("""\b(?:pc|computer|desktop|laptop)(?:'s)?\b""")

    /** "when my PC is off" names the PC but is about the phone, so it is read before [PC]. */
    private val PC_OFF = Regex(
        """\b(?:when|while|if) (?:$MY )?(?:pc|computer|desktop) (?:is |'s )?(?:off|away|unreachable|down|asleep)\b""" +
            """|\bwhen i can'?t reach (?:$MY )?(?:pc|computer)\b""",
    )
    private const val PC_OFF_MARK = "when-away"

    private val PHONE = Regex("""\b(?:phone|phones|phone's|mobile)\b|\bon[- ]device\b""")

    /** The words that say "on this phone", taken out so the rest of the sentence reads plainly. */
    private val PHONE_WORDS = listOf(
        Regex(""" ?\b(?:that (?:is|runs) )?(?:on|for|to|onto) (?:$MY )?(?:phone|mobile)\b""") to "",
        Regex("""\b$MY (?:phone|mobile)(?:'s|s)? (?=(?:\S+ ){0,3}?(?:models?|ai)\b)""") to "my ",
        Regex("""\b(?:phone|mobile)(?:'s)? (?=(?:\S+ ){0,2}?models?\b)""") to "",
        Regex("""\bon[- ]device\b""") to "local",
    )

    private val NEED_WORDS = listOf(
        Need.FAST to Regex(""" (?:for (?:quick|fast|faster|short) (?:answers|replies|responses)|for speed|that(?: is|'s| answers) (?:fast|quick|faster))$"""),
        Need.BEST to Regex(""" (?:for (?:better|the best|smarter|good|everyday) (?:answers|replies|questions|use)|for quality|that(?: is|'s) (?:smart|smarter))$"""),
        Need.SMALL to Regex(""" (?:to save (?:space|storage)|that (?:takes|uses) (?:up )?(?:less|little|the least) (?:space|storage|room)|that(?: is|'s) small)$"""),
    )

    private const val ADJ = "(?:quick|fast|faster|fastest|small|smaller|smallest|light|best|better|big|bigger|smart|smarter|recommended|suggested)"
    private const val DET = "(?:(?:a|an|the|my|some|me a|me the|me an) )?"
    private const val KIND = "(?:(?:local|ai|offline) ){0,4}"
    private const val NAME = "(?:gemma(?: 4)?(?: e2b)?|lfm(?: ?2\\.5)?(?: ?(?:1\\.2|2\\.6)b?)?|liquid(?: ai)?)"
    /** "one" only with a word such as "quick" before it: "get me one for my phone" could be anything. */
    private const val MODEL = "(?:(?:$ADJ )*${KIND}(?:model|models)|(?:$ADJ )+${KIND}one|$NAME(?: model)?)"

    private val CHOOSE = listOf(
        Regex("""^(?:help me )?(?:choose|pick|find|decide on) $DET(?:$ADJ )*${KIND}(?:model|models)(?: to (?:use|download|get|run))?$"""),
        Regex("""^help me (?:with choosing|choosing|picking) $DET(?:$ADJ )*${KIND}(?:model|models)$"""),
        Regex("""^(?:recommend|suggest) $DET(?:$ADJ )*${KIND}(?:model|models)(?: (?:to (?:use|download|get|run)|for me))?$"""),
        Regex("""^(?:which|what) (?:$ADJ )*${KIND}(?:model|models) (?:should|can|could|do you think) (?:i|we|my phone|the phone|this phone|it) (?:use|get|download|run|install)$"""),
        Regex("""^(?:which|what) (?:$ADJ )*${KIND}(?:model|models) (?:is|are|would be) (?:best|good|right)(?: for me| to use| to run| for my needs)?$"""),
        Regex("""^(?:which|what) (?:$ADJ )*${KIND}(?:model|models) do you (?:recommend|suggest)$"""),
    )

    private val DOWNLOAD = Regex("""^(?:download|install|fetch|get) (?:me )?$DET(?<what>$MODEL)(?: for me)?$""")

    private val BENCHMARK = listOf(
        Regex("""^(?:benchmark|speed[- ]?test|test) (?:the speed of )?$DET(?<what>$MODEL)(?:'s)?(?: speed)?$"""),
        Regex("""^(?:check|measure) (?:the speed of $DET(?<what>$MODEL)|how fast $DET(?<what2>$MODEL) is)$"""),
        Regex("""^how (?:fast|quick) (?:is|are) $DET(?<what>$MODEL)$"""),
        Regex("""^run a (?:speed[- ]?test|benchmark)(?: (?:on|of) $DET(?<what>$MODEL))?$"""),
    )

    private val LIST = listOf(
        Regex("""^(?:which|what) ${KIND}models (?:are|do i have|have i got)(?: installed| downloaded| there)?$"""),
        Regex("""^(?:show|list) (?:me )?$DET${KIND}models$"""),
    )

    private val ASSIGN = Regex(
        """^use (?<what>$DET(?:$ADJ|$NAME)(?: ${KIND}(?:model|one))?) (?:for (?<job>quick answers|quick replies|everyday|everyday answers|everyday questions)|(?<away>$PC_OFF_MARK))$""",
    )

    /** The sentence as one of the asks above, or null when it is not about the phone's model. */
    fun command(text: String?): Ask? {
        var said = tidy(text).replace(BASED_ON, "")
        if (said.isEmpty()) return null
        said = said.replace(PC_OFF, PC_OFF_MARK)
        if (PC.containsMatchIn(said)) return null
        val onPhone = PHONE.containsMatchIn(said)
        if (onPhone) {
            for ((words, instead) in PHONE_WORDS) said = said.replace(words, instead)
            said = said.replace(Regex("""\s+"""), " ").trim()
        }

        ASSIGN.matchEntire(said)?.let { m ->
            val which = which(m.groups["what"]!!.value) ?: return null
            val job = m.groups["job"]?.value
            val purpose = if (job != null && job.startsWith("quick")) Purpose.QUICK else Purpose.EVERYDAY
            return Ask.Assign(which, purpose)
        }

        var need: Need? = null
        for ((wanted, words) in NEED_WORDS) {
            val found = words.find(said) ?: continue
            need = wanted
            said = said.removeRange(found.range)
            break
        }

        // "local" says it is about a model on a device, but not which device.
        val local = onPhone || Regex("""\b(?:local|offline|on[- ]device)\b""").containsMatchIn(said)
        val device = if (onPhone) Device.PHONE else Device.UNCLEAR
        val ai = Regex("""\bai\b""").containsMatchIn(said)

        if (CHOOSE.any { it.matches(said) }) {
            if (!local && !ai) return null
            return Ask.Choose(need ?: needFromAdjective(said), device)
        }
        DOWNLOAD.matchEntire(said)?.let { m ->
            val what = m.groups["what"]!!.value
            val named = name(what)
            // "get a model" alone is too loose a sentence; "download/install a model" is not.
            if (said.startsWith("get ") && !local && !ai && named == null) return null
            // "one" means nothing without the phone or a model name.
            if (what.endsWith("one") && !onPhone) return null
            val which = Which(need ?: needFromAdjective(what), named)
            return Ask.Download(which.takeIf { it.need != null || it.name != null }, device)
        }
        for (pattern in BENCHMARK) {
            val m = pattern.matchEntire(said) ?: continue
            val what = group(m, "what") ?: group(m, "what2")
            val named = what?.let { name(it) }
            val softVerb = !said.startsWith("benchmark") && !said.startsWith("speed")
            if (softVerb && !local && named == null) return null
            val which = what?.let { Which(need ?: needFromAdjective(it), named) }
                ?.takeIf { it.need != null || it.name != null }
                ?: need?.let { Which(it) }
            return Ask.Benchmark(which, device)
        }
        if (LIST.any { it.matches(said) }) {
            return if (local) Ask.ListModels(device) else null
        }
        return null
    }

    private fun group(m: MatchResult, name: String): String? = runCatching { m.groups[name]?.value }.getOrNull()

    private fun which(words: String): Which? {
        val w = Which(needFromAdjective(words), name(words))
        return w.takeIf { it.need != null || it.name != null }
    }

    private fun needFromAdjective(words: String): Need? = when {
        Regex("""\b(?:quick|fast|faster|fastest)\b""").containsMatchIn(words) -> Need.FAST
        Regex("""\b(?:small|smaller|smallest|light)\b""").containsMatchIn(words) -> Need.SMALL
        Regex("""\b(?:best|better|big|bigger|smart|smarter)\b""").containsMatchIn(words) -> Need.BEST
        else -> null
    }

    /** The model's name as said, reduced to "gemma", "lfm 1.2", "lfm 2.6" or "lfm". */
    private fun name(words: String): String? {
        val found = Regex(NAME).find(words)?.value ?: return null
        return when {
            found.startsWith("gemma") -> "gemma"
            found.contains("1.2") -> "lfm 1.2"
            found.contains("2.6") -> "lfm 2.6"
            else -> "lfm"
        }
    }

    private val PHONE_REPLY = Regex("""^(?:(?:on|for) )?(?:$MY )?(?:phone|mobile)(?: one)?$""")
    private val PC_REPLY = Regex("""^(?:(?:on|for) )?(?:$MY )?(?:pc|computer|desktop|laptop)(?: one)?$""")

    /** "phone" or "PC", answering the question; null for anything else. */
    fun deviceReply(text: String?): DeviceReply? {
        val said = tidy(text)
        return when {
            PHONE_REPLY.matches(said) -> DeviceReply.PHONE
            PC_REPLY.matches(said) -> DeviceReply.PC
            else -> null
        }
    }

    private val NEED_REPLY = listOf(
        Need.FAST to Regex("""^(?:for )?(?:(?:quick|fast|faster) (?:replies|answers)|speed)$"""),
        Need.BEST to Regex("""^(?:for )?(?:(?:better|the best|smarter) (?:answers|replies)|quality)$"""),
        Need.SMALL to Regex("""^(?:for )?(?:(?:save|saving) (?:space|storage)|(?:the )?smallest)$"""),
    )

    /** "quick replies", "better answers" or "save space", answering "what matters most?". */
    fun needReply(text: String?): Need? {
        val said = tidy(text)
        return NEED_REPLY.firstOrNull { it.second.matches(said) }?.first
    }

    private val DOWNLOAD_YES = Regex("""^(?:(?:yes|yeah|yep|sure) )?(?:(?:go ahead and )?download it|download)$""")

    /** "download it" / "yes, download it": only means anything while an offer is on screen. */
    fun isDownloadYes(text: String?): Boolean = DOWNLOAD_YES.matches(tidy(text))
}
