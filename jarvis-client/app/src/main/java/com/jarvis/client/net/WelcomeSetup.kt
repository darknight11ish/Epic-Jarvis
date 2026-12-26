package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * The welcome setup (docs/JARVIS-API.md section 269; the PC's module is
 * `backend/jarvis_welcome.py`; the owner's five picks of 2026-12-26).
 *
 * The same flow as the desktop's Settings card: ask to scan, scan, the
 * questions after the scan with every option's own words, the plan, saving the
 * presets as jobs, downloads and tests (each asks on the PC's OWN approval
 * card), the check against what others measured (a web search only after its
 * card), and the fixes. Every route is named here and nowhere else; only
 * [confirmedBody] carries `confirm: true`, and the screen calls it only from a
 * button the owner pressed.
 */
object WelcomeSetup {
    const val PATH = "/api/welcome"
    const val SCAN_PATH = "/api/welcome/scan"
    const val ANSWERS_PATH = "/api/welcome/answers"
    const val ACCEPT_PATH = "/api/welcome/accept"
    const val DOWNLOAD_PATH = "/api/welcome/download"
    const val TEST_PATH = "/api/welcome/test"
    const val CHECK_PATH = "/api/welcome/check"
    const val LOOKUP_PATH = "/api/welcome/lookup"
    const val DIAGNOSE_PATH = "/api/welcome/diagnose"
    const val FIX_PATH = "/api/welcome/fix"
    const val APPLY_JOB_PATH = "/api/welcome/apply-job"
    const val SETTINGS_PATH = "/api/welcome/settings"
    const val RESTART_PATH = "/api/welcome/restart"
    const val DISMISS_PATH = "/api/welcome/dismiss"

    /** The routes that carry the owner's confirm. */
    val CONFIRMED = setOf(ACCEPT_PATH, DOWNLOAD_PATH, TEST_PATH, LOOKUP_PATH, FIX_PATH)

    const val HEADING = "Welcome setup"
    const val KICKER = "Atlas looks at this PC's graphics cards, memory and disk (only after " +
        "you say yes), then suggests a preset for each job you use it for. Each download " +
        "and each test asks you first."
    const val MISSING = "This PC's Atlas does not have the welcome setup yet. Run " +
        "apply-patches.ps1 on the PC, then restart Atlas."
    const val CARDS_NOTE = "Each download and each test asks you on its own approval card first."
    const val ALL_OF_THE_ABOVE = "All of the above"

    data class Option(val id: String, val label: String, val detail: String)
    data class Question(
        val id: String,
        val title: String,
        val help: String,
        val multi: Boolean,
        val options: List<Option>,
    )
    data class Job(val job: String, val title: String, val model: String, val label: String, val words: String)
    data class Lookup(val model: String, val words: String)
    data class Found(val model: String, val said: String, val verdict: String)
    data class Fix(val id: String, val kind: String, val job: String, val words: String, val command: String)
    data class Finding(val words: String, val fixes: List<Fix>)

    data class View(
        val step: String,
        val questions: List<Question>,
        val scanWords: String,
        val cardNotes: List<String>,
        val planJobs: List<Job>,
        val planDownloadWords: String,
        val jobs: List<Job>,
        val statusOf: Map<String, String>,
        val checkNotes: List<String>,
        val checkQuestion: String,
        val lookups: List<Lookup>,
        val found: List<Found>,
        val settings: Map<String, String>,
    )

    private fun JsonObject.str(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull ?: ""

    private fun JsonElement?.objects(): List<JsonObject> =
        (this as? JsonArray).orEmpty().mapNotNull { it as? JsonObject }

    private fun question(o: JsonObject): Question? {
        val id = o.str("id").ifEmpty { return null }
        return Question(
            id = id,
            title = o.str("title"),
            help = o.str("help"),
            multi = (o["multi"] as? JsonPrimitive)?.booleanOrNull == true,
            options = o["options"].objects().map { Option(it.str("id"), it.str("label"), it.str("detail")) },
        )
    }

    private fun job(o: JsonObject): Job =
        Job(o.str("job"), o.str("title"), o.str("model"), o.str("label").ifEmpty { o.str("model") }, o.str("words"))

    /** `GET /api/welcome`, as the reading this screen draws. */
    fun parse(body: JsonObject?): View? {
        body ?: return null
        val scan = body["scan"] as? JsonObject
        val notes = scan?.get("cards").objects().mapNotNull { c ->
            val usable = (c["usable"] as? JsonPrimitive)?.booleanOrNull == true
            when {
                usable && c.str("untested_words").isNotEmpty() -> c.str("untested_words")
                !usable && c.str("why_not").isNotEmpty() -> "${c.str("name")}: ${c.str("why_not")}."
                else -> null
            }
        }
        val plan = body["plan"] as? JsonObject
        val status = mutableMapOf<String, String>()
        (body["downloads"] as? JsonObject)?.forEach { (model, v) ->
            (v as? JsonObject)?.str("status")?.let { status["download:$model"] = it }
        }
        (body["tests"] as? JsonObject)?.forEach { (model, v) ->
            (v as? JsonObject)?.str("status")?.let { status["test:$model"] = it }
        }
        val check = body["check"] as? JsonObject
        val settings = (body["settings"] as? JsonObject)?.mapNotNull { (k, v) ->
            (v as? JsonPrimitive)?.contentOrNull?.let { k to it }
        }?.toMap().orEmpty()
        return View(
            step = body.str("step").ifEmpty { "offer" },
            questions = body["questions"].objects().mapNotNull { question(it) },
            scanWords = scan?.str("words").orEmpty(),
            cardNotes = notes,
            planJobs = plan?.get("jobs").objects().map { job(it) },
            planDownloadWords = (plan?.get("downloads") as? JsonObject)?.str("words").orEmpty(),
            jobs = body["jobs"].objects().map { job(it) },
            statusOf = status,
            checkNotes = (check?.get("notes") as? JsonArray).orEmpty()
                .mapNotNull { (it as? JsonPrimitive)?.contentOrNull },
            checkQuestion = check?.str("question").orEmpty(),
            lookups = check?.get("lookups").objects().map { Lookup(it.str("model"), it.str("words")) },
            found = check?.get("lookups_found").objects()
                .map { Found(it.str("model"), it.str("said"), it.str("verdict")) },
            settings = settings,
        )
    }

    /** `POST /api/welcome/diagnose`'s findings. */
    fun findings(body: JsonObject?): List<Finding> =
        body?.get("findings").objects().map { f ->
            Finding(
                f.str("words"),
                f["fixes"].objects().map { Fix(it.str("id"), it.str("kind"), it.str("job"), it.str("words"), it.str("command")) },
            )
        }

    /** The one sentence a write answered with. */
    fun said(body: JsonObject?): String =
        body?.let { it.str("words").ifEmpty { it.str("error") }.ifEmpty { it.str("question") } }.orEmpty()

    /** True when any lookup found a big difference. */
    fun bigDifference(view: View): Boolean =
        view.found.any { it.verdict == "big_low" || it.verdict == "big_high" }

    /** The answers after the scan, from the owner's picks. */
    fun answersBody(picks: Map<String, List<String>>, limitGb: Int?): String = buildJsonObject {
        for ((id, values) in picks) {
            if (id == "uses") {
                put(id, buildJsonArray { values.forEach { add(it) } })
            } else if (values.isNotEmpty()) {
                put(id, values.first())
            }
        }
        if (limitGb != null && limitGb > 0) put("limit_gb", limitGb)
    }.toString()

    /** A body with no confirm. Never for a confirmed route. */
    fun plainBody(fields: Map<String, String> = emptyMap()): String = buildJsonObject {
        fields.forEach { (k, v) -> put(k, v) }
    }.toString()

    /** The scan answer: `allow` true only for "Yes, scan this PC". */
    fun scanBody(allow: Boolean): String = buildJsonObject { put("allow", allow) }.toString()

    /** A confirmed step's body - only from a button the owner pressed. */
    fun confirmedBody(fields: Map<String, String> = emptyMap()): String = buildJsonObject {
        fields.forEach { (k, v) -> put(k, v) }
        put("confirm", true)
    }.toString()

    /** The first option of a single-choice question is the recommended one. */
    fun initialPicks(view: View): Map<String, List<String>> =
        view.questions.associate { q ->
            q.id to if (q.multi) listOf("everyday") else listOfNotNull(q.options.firstOrNull()?.id)
        }
}
