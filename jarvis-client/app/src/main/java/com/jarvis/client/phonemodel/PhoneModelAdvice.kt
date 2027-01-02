package com.jarvis.client.phonemodel

import com.jarvis.client.localai.BenchmarkResult
import com.jarvis.client.localai.DeviceTiers
import com.jarvis.client.localai.LocalAiModel
import com.jarvis.client.localai.ModelStore
import com.jarvis.client.modeldl.RecommendedModels
import java.util.Locale

/**
 * Which model suits what the owner wants, this phone's memory and its free
 * space, and the words that say so.
 *
 * Only the fixed suggestions in [RecommendedModels] are ever offered: a chat
 * sentence adds no new source of models. Every size comes from those entries
 * and every speed from this phone's own speed tests, so no number is made up.
 *
 * Pure Kotlin: `PhoneModelChatTest` runs it on a plain JVM.
 */
object PhoneModelAdvice {

    /** The suggestion for [need] on this phone, or null when none fits its memory. */
    fun pick(need: Need, tier: DeviceTiers.Tier): RecommendedModels.Entry? {
        val preferred = when (need) {
            Need.BEST -> listOf(RecommendedModels.LFM25_2_6B, RecommendedModels.LFM25_1_2B)
            Need.FAST, Need.SMALL -> listOf(RecommendedModels.LFM25_1_2B)
        }
        return preferred.firstOrNull { it.bytes <= tier.maxModelBytes }
    }

    /** The suggestion the owner named ("gemma", "lfm 1.2"), or null. */
    fun named(name: String): RecommendedModels.Entry? = when (name) {
        "gemma" -> RecommendedModels.GEMMA4_E2B
        "lfm 1.2" -> RecommendedModels.LFM25_1_2B
        "lfm 2.6", "lfm" -> RecommendedModels.LFM25_2_6B
        else -> null
    }

    /** Which of the models already on the phone [which] means, or null. */
    fun onPhone(which: Which, models: List<LocalAiModel>): LocalAiModel? {
        val fitting = models.filter { it.verdict.fits }
        which.name?.let { name ->
            val word = name.removePrefix("lfm ").let { if (it == name) name else it + "b" }
            return fitting.filter { it.name.lowercase(Locale.ROOT).contains(word) }.maxByOrNull { it.bytes }
        }
        return when (which.need) {
            Need.FAST, Need.SMALL -> fitting.minByOrNull { it.bytes }
            Need.BEST -> fitting.maxByOrNull { it.bytes }
            null -> null
        }
    }

    /** Where a suggestion picked for [need] is put to work once it is on the phone. */
    fun purposeFor(need: Need?): Purpose? = when (need) {
        Need.FAST -> Purpose.QUICK
        Need.BEST -> Purpose.EVERYDAY
        Need.SMALL, null -> null
    }

    fun hasRoom(entry: RecommendedModels.Entry, freeBytes: Long): Boolean =
        entry.bytes <= freeBytes - ModelStore.MIN_FREE_BYTES

    /** The newest speed this phone measured for the file, or null. [history] is newest first. */
    fun speed(fileName: String, history: List<BenchmarkResult>): Double? =
        history.firstOrNull { it.modelName.equals(fileName, ignoreCase = true) }?.tokensPerSecond
}

/** Every sentence of choosing, downloading and testing by chat. */
object PhoneModelWords {

    const val WHICH_DEVICE = "Do you mean the model on this phone, or the one on your PC?"
    const val THIS_PHONE = "This phone"
    const val MY_PC = "My PC"
    const val ASKING_PC = "Asking your PC."

    const val QUICK_BUTTON = "Quick replies"
    const val BEST_BUTTON = "Better answers"
    const val SPACE_BUTTON = "Save space"
    const val DOWNLOAD = "Download"
    const val TEST = "Test its speed"
    const val TURN_ON_AND_TEST = "Turn on and test"
    const val USE_FOR_QUICK = "Use the fastest for quick answers"
    const val CLOSE = "Close"
    const val NOT_NOW = "Not now"

    const val TITLE = "Model on this phone"

    private fun size(bytes: Long) = DeviceTiers.bytesText(bytes)

    fun intro(tier: DeviceTiers.Tier, freeBytes: Long): String {
        val fitting = RecommendedModels.fitting(tier.maxModelBytes).size
        val memory = if (tier.ramKnown) {
            String.format(Locale.UK, "%.1f GB of memory", tier.totalRamGb)
        } else {
            "an unknown amount of memory"
        }
        return "This phone has $memory and ${size(freeBytes)} free. $fitting of the " +
            "${RecommendedModels.ALL.size} recommended models fit it. What matters most: quick " +
            "replies, better answers, or saving space? You can keep more than one, for example " +
            "one for quick answers and one for when your PC is off."
    }

    fun nothingFits(tier: DeviceTiers.Tier): String =
        "None of the recommended models fits this phone: it can run a model of about " +
            "${size(tier.maxModelBytes)} at most. A smaller one can be added by pasting its link " +
            "on the Local AI screen."

    fun offer(entry: RecommendedModels.Entry, freeBytes: Long, tier: DeviceTiers.Tier, speed: Double?): String {
        val gemma = RecommendedModels.GEMMA4_E2B
        val other = if (entry == RecommendedModels.LFM25_2_6B && gemma.bytes <= tier.maxModelBytes) {
            " Another choice is Google's Gemma 4 (${size(gemma.bytes)}): smarter but bigger, and " +
                "its speed on this phone isn't measured. Say \"download Gemma on my phone\"."
        } else {
            ""
        }
        val measured = speed?.let { String.format(Locale.UK, " Measured here before: %.1f tokens per second.", it) } ?: ""
        return "${entry.title}: ${entry.line}$measured It would use ${size(entry.bytes)} of your " +
            "${size(freeBytes)} free. ${entry.licence}. Nothing downloads until you tap Download or say \"download it\".$other"
    }

    fun alreadyHere(fileName: String): String = "$fileName is already on this phone."

    fun tooBig(entry: RecommendedModels.Entry, tier: DeviceTiers.Tier): String =
        "${entry.title} is ${size(entry.bytes)}, and this phone can run a model of about " +
            "${size(tier.maxModelBytes)} at most."

    fun noRoom(entry: RecommendedModels.Entry, freeBytes: Long): String =
        "${entry.title} needs ${size(entry.bytes)}, and this phone has ${size(freeBytes)} free. " +
            "${ModelStore.RESERVE_WORDS} Nothing was downloaded."

    fun downloadStarted(entry: RecommendedModels.Entry): String =
        "Downloading ${entry.title}. Progress shows below the chat."

    fun chosen(fileName: String, purpose: Purpose): String = "$fileName now answers ${purpose.words}."

    const val QUICK_ANSWERS_OFF = "Quick answers is off. Say \"turn on quick answers\" to use it."
    const val LOCAL_AI_OFF_HINT = "Local AI is off. Say \"turn on the phone's model\" to use it."
    const val OFF_FOR_TEST = "Local AI is off, so the phone won't run a model yet."
    const val NONE_HERE =
        "There is no model on this phone yet. Say \"help me choose a model for my phone\"."
    const val NOT_HAVE =
        "That model isn't on this phone. Say \"download\" and its name, and Atlas will show the size first."
    const val TEST_RUNNING = "A speed test is already running."
    const val STOPPED = "Stopped, because the Local AI screen opened."
    const val TEST_FAILED = "The model did not finish the test."
    const val ALREADY_DOWNLOADING = "A model is already downloading. Wait for it to finish."

    fun testing(names: List<String>): String =
        "Testing ${names.size} ${if (names.size == 1) "model" else "models"} on this phone. Each can " +
            "take up to a minute. The result shows below the chat."

    fun testingNow(name: String, index: Int, total: Int): String = "Testing $name ($index of $total)..."

    fun failedTest(name: String, why: String): String = "$name: couldn't be tested. $why"

    fun list(
        models: List<LocalAiModel>,
        history: List<BenchmarkResult>,
        chosen: Map<Purpose, String?>,
    ): String {
        if (models.isEmpty()) return NONE_HERE
        val lines = models.joinToString("\n") { model ->
            val jobs = chosen.filterValues { it == model.name }.keys.joinToString(" and ") { it.words }
            val speed = PhoneModelAdvice.speed(model.name, history)
                ?.let { String.format(Locale.UK, ", %.1f tokens per second", it) } ?: ", speed not tested"
            "- ${model.name}: ${size(model.bytes)}$speed" +
                (if (jobs.isEmpty()) "" else ", chosen $jobs") +
                (if (model.verdict.fits) "" else ", too big for this phone")
        }
        return "On this phone:\n$lines"
    }
}
