package com.jarvis.client.net

/**
 * The benchmark choices box on the phone (2026-12-16; the owner: "Add to the
 * PR now"). The phone's copy of jarvis-desktop/src/bench-choices.js.
 *
 * Brain, Model, Measured results lets the owner pick which benchmark suites to
 * run and at which sizes, and turns the picks into ONE chat sentence, such as
 * "run the speed suite at 48k with a 32k prompt and 5 repeats". The box puts
 * that sentence in the chat box for the owner to read and send: it sends
 * nothing and starts nothing itself. The PC reads the sentence through the
 * same door a typed one goes through (backend/jarvis_quick.py
 * `bench_options`), so every rule stays in one place on the PC: sizes are
 * checked against that PC, one run at a time, and no run while Atlas is
 * answering.
 *
 * The lists and sentences are pinned in contract/bench-choices.json, which
 * BenchChoicesTest, the desktop's tests and the PC's own tests all read.
 */
object BenchChoices {

    data class Suite(val id: String, val label: String, val word: String)

    val SUITES: List<Suite> = listOf(
        Suite("speed", "Speed", "speed"),
        Suite("coding", "Coding", "coding"),
        Suite("general", "General", "general"),
        Suite("tool_calling", "Tool-calling", "tool-calling"),
        Suite("vision_ocr", "Vision / OCR", "vision"),
    )

    /** 0 means "the lane's usual window". */
    val NUM_CTX: List<Int> = listOf(0, 8192, 16384, 24576, 32768, 49152, 65536)
    val PREFILL_TOKENS: List<Int> = listOf(512, 2048, 8192, 16384, 32768, 49152)
    val NUM_PREDICT: List<Int> = listOf(64, 128, 256)
    val REPEATS: List<Int> = (1..9).toList()

    data class Choices(
        val suites: Set<String> = SUITES.map { it.id }.toSet(),
        val numCtx: Int = 0,
        val prefillTokens: Int = 512,
        val numPredict: Int = 128,
        val repeats: Int = 3,
    )

    val DEFAULTS = Choices()

    const val TITLE = "Benchmark choices"
    const val NOTE = "Pick what to measure. This puts the request in the chat box for you to read and " +
        "send; nothing runs until you send it, and Atlas checks every size against your PC."
    const val SPEED_ONLY = "Prompt length, answer length and repeats change the Speed suite only."
    const val NONE_PICKED = "Pick at least one suite."

    /** The line under the choices: what Atlas will be asked. */
    fun saidLine(c: Choices): String = sentence(c).let { if (it.isEmpty()) NONE_PICKED else "Atlas will be asked: \"$it\"" }
    const val PUT_IN_CHAT = "Put in the chat box"

    /** "32k" for whole thousands of 1024, else "512-token". */
    fun sizeWords(n: Int): String = if (n >= 2048 && n % 1024 == 0) "${n / 1024}k" else "$n-token"

    private fun listWords(words: List<String>): String = when (words.size) {
        0 -> ""
        1 -> words[0]
        else -> words.dropLast(1).joinToString(", ") + " and " + words.last()
    }

    /** A choice outside the fixed lists falls back to its default. */
    private fun pick(list: List<Int>, value: Int, fallback: Int) = if (value in list) value else fallback

    /**
     * The chat sentence for [c], or "" when no suite is picked. Prompt length,
     * answer length and repeats only change the Speed suite, so they are said
     * only when Speed is picked.
     */
    fun sentence(c: Choices): String {
        val picked = SUITES.filter { it.id in c.suites }
        if (picked.isEmpty()) return ""
        var words = if (picked.size == SUITES.size) {
            "run the benchmark suites"
        } else {
            "run the ${listWords(picked.map { it.word })} suite${if (picked.size == 1) "" else "s"}"
        }
        val ctx = pick(NUM_CTX, c.numCtx, DEFAULTS.numCtx)
        if (ctx != 0) words += " at ${sizeWords(ctx)}"
        val dials = mutableListOf<String>()
        if (picked.any { it.id == "speed" }) {
            val pre = pick(PREFILL_TOKENS, c.prefillTokens, DEFAULTS.prefillTokens)
            val pred = pick(NUM_PREDICT, c.numPredict, DEFAULTS.numPredict)
            val rep = pick(REPEATS, c.repeats, DEFAULTS.repeats)
            if (pre != DEFAULTS.prefillTokens) dials += "a ${sizeWords(pre)} prompt"
            if (pred != DEFAULTS.numPredict) dials += "$pred-token answers"
            if (rep != DEFAULTS.repeats) dials += "$rep repeat${if (rep == 1) "" else "s"}"
        }
        if (dials.isNotEmpty()) words += " with ${listWords(dials)}"
        return words
    }

    /** What a size button shows: "Usual for the lane" or "32,768 tokens". */
    fun sizeLabel(n: Int): String =
        if (n == 0) "Usual for the lane" else "%,d tokens".format(java.util.Locale.US, n)

    /** The next value after [now] in [list], wrapping to the first. */
    fun next(list: List<Int>, now: Int): Int {
        val i = list.indexOf(now)
        return list[(i + 1).mod(list.size)]
    }
}
