package com.jarvis.client.modeldl

import com.jarvis.client.localai.DeviceTiers
import com.jarvis.client.localai.LocalAiCommand

/**
 * How far this phone's own downloads are (the owner's pick, 2026-12-31,
 * "Download status"): the speed and time left, and the questions the phone
 * answers itself by typed chat and Atlas Live. The PC knows nothing of a
 * download on the phone, so sending the question on would get a wrong answer.
 *
 * Pure Kotlin, no Android types: `DownloadStatusTest` runs it on a plain JVM.
 */
data class DownloadPace(val bytesPerSecond: Long, val secondsLeft: Long?, val atMillis: Long) {
    /** "8 MB a second, about 2 minutes left", or null when the numbers are too old to say. */
    fun words(nowMillis: Long): String? {
        if (nowMillis - atMillis > STALE_MS) return null
        val speed = "${DeviceTiers.bytesText(bytesPerSecond)} a second"
        return secondsLeft?.let { "$speed, ${timeLeft(it)} left" } ?: speed
    }

    companion object {
        /** With no new bytes for this long, an old speed is not repeated. */
        const val STALE_MS = 30_000L

        /** Rounded on purpose: a time left that jumps by the second looks made up. */
        fun timeLeft(seconds: Long): String = when {
            seconds < 60 -> "under a minute"
            seconds < 90 -> "about a minute"
            seconds < 3600 -> "about ${(seconds + 30) / 60} minutes"
            else -> {
                val hours = seconds / 3600
                val minutes = (seconds % 3600) / 60
                val h = if (hours == 1L) "1 hour" else "$hours hours"
                if (minutes == 0L) "about $h" else "about $h $minutes min"
            }
        }
    }
}

/**
 * Turns "this many bytes so far" into a [DownloadPace], over the last
 * [WINDOW_MS]. It says nothing until it has watched for [STABLE_MS], so the
 * first burst of a download is never shown as its speed.
 */
class DownloadMeter {
    private val samples = ArrayDeque<Pair<Long, Long>>() // time, bytes

    fun add(copied: Long, total: Long?, nowMillis: Long): DownloadPace? {
        // Fewer bytes than before: a new file or a restart.
        if (samples.isNotEmpty() && copied < samples.last().second) samples.clear()
        samples.addLast(nowMillis to copied)
        while (samples.size > 2 && nowMillis - samples[1].first >= WINDOW_MS) samples.removeFirst()
        val (since, then) = samples.first()
        val span = nowMillis - since
        if (span < STABLE_MS || copied <= then) return null
        val speed = (copied - then) * 1000 / span
        if (speed <= 0) return null
        val left = total?.takeIf { it > copied }?.let { (it - copied) / speed }
        return DownloadPace(speed, left, nowMillis)
    }

    companion object {
        const val STABLE_MS = 5_000L
        const val WINDOW_MS = 20_000L
    }
}

/** What a download on this phone is doing, as much as the questions need. */
sealed interface DownloadNow {
    data object Nothing : DownloadNow
    data class Checking(val name: String) : DownloadNow
    data class Running(val name: String, val copied: Long, val total: Long?, val pace: DownloadPace?) : DownloadNow

    /** The last one ended; [words] is what the screen says about it. */
    data class Ended(val words: String) : DownloadNow
}

/** Whole sentences only, like [LocalAiCommand]: a miss goes to the PC as an ordinary question. */
object DownloadStatus {

    /** Which sentence it was: who else could be meant decides who answers. */
    enum class Kind {
        /** Names a download; the PC has nothing to say about the phone's. */
        DOWNLOAD,

        /** "how's the download going": the PC answers this one too (jarvis_quick._K_NOW). */
        DOWNLOAD_ALSO_PC,

        /** "what's the status": the phone's only while it is really downloading. */
        GENERAL,
    }

    private const val WHICH = """(?:the |that |my |this )?(?:model |speech model |file )?download"""

    private val DOWNLOAD = listOf(
        Regex("""^how (?:far|far along|far through) (?:is|has) $WHICH(?: got| gotten)?$"""),
        Regex("""^how (?:long|much longer)(?: is left| left)? (?:on|for|until|till) $WHICH(?: is done| finishes)?$"""),
        Regex("""^how long (?:will|does|is) $WHICH (?:going to )?take$"""),
        Regex("""^(?:what(?:'s| is| are you) downloading|are you downloading (?:anything|something)|is (?:anything|something) downloading)(?: right now| on (?:the|this|my) phone)?$"""),
        Regex("""^(?:is|has) $WHICH (?:done|finished|ready)(?: yet)?$"""),
        Regex("""^(?:download (?:status|progress)|(?:what(?:'s| is) )?the download (?:status|progress))$"""),
    )

    private val DOWNLOAD_ALSO_PC = listOf(
        Regex("""^how(?:'s| is) (?:the|that|my) download (?:going|coming(?: along)?)$"""),
    )

    private val GENERAL = listOf(
        Regex("""^(?:what(?:'s| is) )?(?:the )?(?:status|progress)(?: update)?$"""),
        Regex("""^how far (?:along|through) (?:are you|is it)$"""),
        Regex("""^(?:are you |is it )?(?:done|finished)(?: yet)?$"""),
        Regex("""^(?:any|got any) progress(?: yet)?$"""),
    )

    private val WAKE = Regex("""^(?:hey atlas|atlas)\s*[,:;-]?\s*""")
    private val POLITE = Regex("""^(?:please |can you tell me |could you tell me |tell me |and |so )""")

    fun kind(text: String?): Kind? {
        var said = LocalAiCommand.normalise(text).replace('’', '\'')
        said = said.replaceFirst(WAKE, "").replaceFirst(POLITE, "").removeSuffix(" please").trim()
        return when {
            said.isEmpty() -> null
            DOWNLOAD.any { it.matches(said) } -> Kind.DOWNLOAD
            DOWNLOAD_ALSO_PC.any { it.matches(said) } -> Kind.DOWNLOAD_ALSO_PC
            GENERAL.any { it.matches(said) } -> Kind.GENERAL
            else -> null
        }
    }

    /**
     * The phone's answer, or null when the words should go on as usual.
     * [pcReachable] false also means a phone with no PC.
     */
    fun answer(
        text: String?,
        model: DownloadNow,
        speech: DownloadNow,
        pcReachable: Boolean,
        nowMillis: Long,
    ): String? {
        val kind = kind(text) ?: return null
        val active = listOf(model, speech).filter { it is DownloadNow.Running || it is DownloadNow.Checking }
        if (active.isNotEmpty()) {
            val lines = active.joinToString(" ") { line(it, nowMillis) }
            return if (kind == Kind.GENERAL && pcReachable) "$lines $ASK_PC" else lines
        }
        if (kind == Kind.GENERAL) return null
        if (kind == Kind.DOWNLOAD_ALSO_PC && pcReachable) return null
        val last = (model as? DownloadNow.Ended ?: speech as? DownloadNow.Ended)?.words
        return buildString {
            append(NOTHING)
            if (last != null) append(" The last one: ").append(last)
            if (pcReachable) append(' ').append(ASK_PC)
        }
    }

    private fun line(now: DownloadNow, nowMillis: Long): String = when (now) {
        is DownloadNow.Checking -> "This phone is checking the size of ${now.name} before downloading it."
        is DownloadNow.Running -> {
            val amount = ModelDownloadWords.progress(now.copied, now.total).removePrefix("Downloading: ")
            val pace = now.pace?.words(nowMillis)?.let { " $it." }.orEmpty()
            "This phone is downloading ${now.name}: $amount$pace"
        }
        else -> ""
    }

    const val NOTHING = "Nothing is downloading on this phone."

    /** "what is atlas doing" is the PC's sentence (jarvis_quick._K_NOW), and none of the above. */
    const val ASK_PC = "For what your PC is doing, ask \"what is Atlas doing\"."
}
