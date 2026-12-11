package com.jarvis.client.localai

import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

/**
 * One speed test of the model on this phone.
 *
 * Every number here is something the phone measured about itself. The speed
 * comes from the native engine's own counters (never a Kotlin stopwatch around
 * a generation), the load time is a stopwatch around the load call, and the
 * memory is the app's own footprint as Android reports it. A figure the phone
 * could not measure is `null` and the screen says "not measured": nothing is
 * invented to fill a gap.
 */
data class BenchmarkResult(
    val atMillis: Long,
    val modelName: String,
    val quant: String?,
    val modelBytes: Long,
    val engineVersion: String,
    val threads: Int,
    val contextTokens: Int,
    /** How long loading the model took, or null when this load was not timed. */
    val loadMillis: Long?,
    val promptTokens: Long?,
    val generatedTokens: Long?,
    val generateMillis: Long?,
    /** How much bigger the app got between "before load" and "after answering", or null. */
    val memoryBytes: Long?,
    val stoppedAtTimeLimit: Boolean,
) {

    val tokensPerSecond: Double?
        get() {
            val tokens = generatedTokens ?: return null
            val millis = generateMillis ?: return null
            return if (tokens > 0 && millis > 0) tokens * 1000.0 / millis else null
        }

    fun toJson(): JSONObject = JSONObject().apply {
        put("at", atMillis)
        put("model", modelName)
        put("quant", quant ?: JSONObject.NULL)
        put("bytes", modelBytes)
        put("engine", engineVersion)
        put("threads", threads)
        put("ctx", contextTokens)
        put("load_ms", loadMillis ?: JSONObject.NULL)
        put("prompt_tokens", promptTokens ?: JSONObject.NULL)
        put("generated_tokens", generatedTokens ?: JSONObject.NULL)
        put("generate_ms", generateMillis ?: JSONObject.NULL)
        put("memory_bytes", memoryBytes ?: JSONObject.NULL)
        put("stopped", stoppedAtTimeLimit)
    }

    companion object {

        fun fromJson(o: JSONObject): BenchmarkResult? {
            val model = o.optString("model").takeIf { it.isNotEmpty() } ?: return null
            fun long(key: String): Long? = if (o.has(key) && !o.isNull(key)) o.optLong(key) else null
            return BenchmarkResult(
                atMillis = o.optLong("at"),
                modelName = model,
                quant = if (o.isNull("quant")) null else o.optString("quant").ifEmpty { null },
                modelBytes = o.optLong("bytes"),
                engineVersion = o.optString("engine"),
                threads = o.optInt("threads"),
                contextTokens = o.optInt("ctx"),
                loadMillis = long("load_ms"),
                promptTokens = long("prompt_tokens"),
                generatedTokens = long("generated_tokens"),
                generateMillis = long("generate_ms"),
                memoryBytes = long("memory_bytes"),
                stoppedAtTimeLimit = o.optBoolean("stopped"),
            )
        }
    }
}

/** Where the history text lives. Android keeps it in one private file. */
interface BenchmarkFile {

    fun read(): String?

    fun write(text: String)
}

/**
 * The reviewable list of past speed tests, newest first.
 *
 * It lives in this app's own private storage, is never uploaded, is not part
 * of any backup (the app turns backup off), and holds no chat text - only
 * model names, sizes and timings. The list is capped so it can never grow
 * without bound.
 */
class BenchmarkHistory(private val file: BenchmarkFile) {

    fun all(): List<BenchmarkResult> {
        val text = runCatching { file.read() }.getOrNull()?.takeIf { it.isNotBlank() } ?: return emptyList()
        return runCatching {
            val array = JSONArray(text)
            (0 until array.length()).mapNotNull { BenchmarkResult.fromJson(array.getJSONObject(it)) }
        }.getOrDefault(emptyList())
    }

    fun add(result: BenchmarkResult): List<BenchmarkResult> {
        val next = (listOf(result) + all()).take(MAX_ENTRIES)
        save(next)
        return next
    }

    fun clear() = save(emptyList())

    private fun save(list: List<BenchmarkResult>) {
        val array = JSONArray()
        list.forEach { array.put(it.toJson()) }
        runCatching { file.write(array.toString()) }
    }

    companion object {

        const val MAX_ENTRIES = 30
    }
}

/** Reads the app's own memory footprint in bytes; 0 means "could not read". */
fun interface MemoryProbe {

    fun residentBytes(): Long
}

/** The plain words the benchmark plate uses. */
object BenchmarkWords {

    const val HEADING = "Speed test"

    const val INTRO =
        "Asks the loaded model one short fixed question and measures how fast it answers. " +
            "It uses only this phone, sends nothing anywhere, and the results stay here."

    const val RUN = "Run speed test"

    const val RUNNING = "Testing... this takes up to a minute."

    const val HISTORY = "Past tests on this phone"

    const val NONE_YET = "No tests yet. Load a model, then tap Run speed test."

    const val CLEAR = "Clear history"

    const val LOAD_FIRST = "Load a model first, then run the speed test."

    const val TURN_ON_FIRST = "Turn the on-device model on first."

    const val NOT_MEASURED = "not measured"

    /** The one fixed question, so two runs are comparable. */
    const val PROMPT = "Explain in three short sentences why the sky looks blue."

    /** A short reply: long enough to average, short enough to finish fast. */
    const val MAX_TOKENS = 96

    /** Near-greedy, so two runs write about the same text. */
    const val TEMPERATURE = 0.1f

    fun speed(tps: Double?): String =
        if (tps == null) NOT_MEASURED else String.format(Locale.UK, "%.1f tokens per second", tps)

    fun loadTime(millis: Long?): String =
        if (millis == null) NOT_MEASURED else String.format(Locale.UK, "%.1f s to load", millis / 1000.0)

    fun memory(bytes: Long?): String =
        if (bytes == null || bytes <= 0L) NOT_MEASURED else "about ${DeviceTiers.bytesText(bytes)} of memory"

    fun summary(r: BenchmarkResult): String =
        "${r.modelName}${r.quant?.let { " ($it)" } ?: ""}: ${speed(r.tokensPerSecond)}, " +
            "${loadTime(r.loadMillis)}, ${memory(r.memoryBytes)}" +
            if (r.stoppedAtTimeLimit) ". Stopped early at the time limit." else "."
}

/** A history file that lives only in memory: the default, and what tests use. */
class InMemoryBenchmarkFile(private var text: String? = null) : BenchmarkFile {

    override fun read(): String? = text

    override fun write(text: String) {
        this.text = text
    }
}
