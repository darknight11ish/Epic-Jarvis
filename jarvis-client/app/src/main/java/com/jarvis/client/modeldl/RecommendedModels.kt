package com.jarvis.client.modeldl

import com.jarvis.client.localai.DeviceTiers

/**
 * The models the Local AI screen suggests, so the phone's backup can be
 * switched on with one tap instead of a hunt for a file (the owner's pick of
 * 2026-12-18, option 1: "a recommended model with one-tap download").
 *
 * Two of the entries are Liquid AI's LFM2.5 in the Q4_K_M format, chosen on
 * 2026-12-19 from Artificial Analysis's phone ranking of 2026-08-24 (LFM2.5
 * 2.6B was the best mix of speed, memory and quality) and checked against the
 * engine this app carries: its llama.cpp copy knows the `lfm2` architecture,
 * and the files carry a ChatML template, which [com.jarvis.client.localai.LocalAiPrompt]
 * reads from the header. The size and SHA-256 of each file were read from
 * Hugging Face's own file list on 2026-12-19; a download whose fingerprint
 * differs keeps nothing ([CheckedStream]).
 *
 * The third, added the same day, is Google's Gemma 4 E2B for the LiteRT-LM
 * engine ([GEMMA4_E2B]).
 *
 * This is not a catalogue (CLAUDE.md keeps the phone free of one): it is three
 * fixed suggestions, never fetched or updated from anywhere, and the paste-a-
 * link plate stays for every other model. Nothing downloads until the owner
 * taps, the same Wi-Fi rule and size and fit check apply, and the request is
 * the same plain one [ModelDownloadAndroid] sends for a pasted link.
 *
 * Pure Kotlin, no Android types: `RecommendedModelsTest` holds every entry.
 */
object RecommendedModels {

    /** One suggested model file. */
    data class Entry(
        /** The file name it lands under, exactly as on the site. */
        val fileName: String,
        /** What the owner reads, in a few words. */
        val title: String,
        /** One plain sentence on what it is for. */
        val line: String,
        /** The direct https link to the file. */
        val link: String,
        /** The file's SHA-256, as the site lists it. */
        val sha256: String,
        /** The file's size in bytes, as the site lists it. */
        val bytes: Long,
        /** The licence's name and who it is from. */
        val licence: String,
    )

    /** The bigger, better model: fits every phone with 8 GB of memory or more. */
    val LFM25_2_6B = Entry(
        fileName = "LFM2.5-2.6B-Q4_K_M.gguf",
        title = "LFM2.5 2.6B (recommended)",
        line = "The best balance of speed and answers for a phone, from Liquid AI. " +
            "Needs about 8 GB of phone memory.",
        link = "https://huggingface.co/LiquidAI/LFM2.5-2.6B-GGUF/resolve/main/LFM2.5-2.6B-Q4_K_M.gguf",
        sha256 = "02a8b7e17487d326e46d68ce0ba24211e1b80a14c4cd0597fa73c1cd697f52ed",
        bytes = 1_674_455_040L,
        licence = "Liquid AI's LFM Open License v1.0",
    )

    /** The small, quick model: for phones with less memory, or for faster replies. */
    val LFM25_1_2B = Entry(
        fileName = "LFM2.5-1.2B-Instruct-Q4_K_M.gguf",
        title = "LFM2.5 1.2B (smaller, faster)",
        line = "Answers faster, but simpler. Fits phones with less memory.",
        link = "https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF/resolve/main/LFM2.5-1.2B-Instruct-Q4_K_M.gguf",
        sha256 = "b1b3de114215d9507409a662a501a631095a479a419584e8a2ded6304b19b4f5",
        bytes = 730_895_168L,
        licence = "Liquid AI's LFM Open License v1.0",
    )

    /**
     * Google's Gemma 4 E2B for its own engine, LiteRT-LM (option 3 of the
     * owner's picks, 2026-12-18). It can do more than the LFM2.5 models, but
     * Google lists its speed for new phones only, and on the owner's
     * Snapdragon 8+ Gen 1 it is unmeasured. Not gated on Hugging Face.
     */
    val GEMMA4_E2B = Entry(
        fileName = "gemma-4-E2B-it.litertlm",
        title = "Gemma 4 E2B (Google's engine)",
        line = "Google's own small model, on Google's engine. It can look at photos. Smarter, but " +
            "bigger and slower on older phones; its speed on this phone is not measured yet.",
        link = "https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/main/gemma-4-E2B-it.litertlm",
        sha256 = "181938105e0eefd105961417e8da75903eacda102c4fce9ce90f50b97139a63c",
        bytes = 2_588_147_712L,
        licence = "Apache 2.0, from Google",
    )

    /** Every suggestion, best first. */
    val ALL: List<Entry> = listOf(LFM25_2_6B, LFM25_1_2B, GEMMA4_E2B)

    /** The suggestions this phone can run: those no bigger than its model budget ([DeviceTiers.Tier.maxModelBytes]). */
    fun fitting(maxModelBytes: Long): List<Entry> = ALL.filter { it.bytes <= maxModelBytes }

    /** What a suggestion's row says about this phone. */
    sealed interface Row {
        val entry: Entry

        /** It fits and is not here yet: show its Download button. */
        data class Get(override val entry: Entry) : Row

        /** The file is already on this phone. */
        data class Here(override val entry: Entry) : Row

        /** Too big for this phone's memory. */
        data class TooBig(override val entry: Entry) : Row
    }

    /** One row per suggestion, given this phone's budget and the names already on it. */
    fun rows(maxModelBytes: Long, onPhone: Collection<String>): List<Row> = ALL.map { entry ->
        when {
            onPhone.any { it.equals(entry.fileName, ignoreCase = true) } -> Row.Here(entry)
            entry.bytes > maxModelBytes -> Row.TooBig(entry)
            else -> Row.Get(entry)
        }
    }
}

/** Every sentence of the suggestions. Plain words, held still by `RecommendedModelsTest`. */
object RecommendedModelWords {
    const val TITLE = "Recommended models"
    const val HELP =
        "Pick one and Atlas downloads it from Hugging Face, checks its fingerprint and keeps it on " +
            "this phone. It answers when your PC can't be reached, once Local AI is on."

    fun button(entry: RecommendedModels.Entry): String = "Download (${DeviceTiers.bytesText(entry.bytes)})"

    const val CHECKING = "Checking the size and whether it fits this phone..."

    const val HERE = "Already on this phone."

    fun tooBig(entry: RecommendedModels.Entry, maxModelBytes: Long): String =
        "Too big for this phone: it is ${DeviceTiers.bytesText(entry.bytes)}, and this phone can run " +
            "about ${DeviceTiers.bytesText(maxModelBytes)}."

    fun licenceLine(entry: RecommendedModels.Entry): String = "Licence: ${entry.licence}."
}
