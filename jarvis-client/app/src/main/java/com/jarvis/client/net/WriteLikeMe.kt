package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * "Write like me" (jarvis_voiceprint.py): the owner's own writing samples, the
 * ON/OFF switch, and the question Forget asks first.
 *
 * Pure Kotlin, no Android types - the JVM test (`VoiceprintTest`) runs it on a
 * plain JVM. The desktop page (src/voiceprint-settings.js) renders the same
 * words; both send ONE change per tap and neither raises an approval card -
 * these are local settings, so rule 4's "held on a stale link" is the only
 * holding that applies.
 */
object WriteLikeMe {
    const val PATH = "/api/voiceprint"
    const val SAMPLE_PATH = "/api/voiceprint/sample"
    const val FORGET_PATH = "/api/voiceprint/forget"
    const val ENABLED_PATH = "/api/voiceprint/enabled"
    const val TRAINING_PATH = "/api/voiceprint/training"
    const val DRAFT_PATH = "/api/voiceprint/training/draft"
    const val PICK_PATH = "/api/voiceprint/training/pick"
    const val SCORE_PATH = "/api/voiceprint/score"
    const val EDIT_PATH = "/api/voiceprint/learn_edit"
    const val TYPES_PATH = "/api/voiceprint/types"
    const val TYPES_REMOVE_PATH = "/api/voiceprint/types/remove"
    const val MAX_TEXT = 4000

    const val TITLE = "Write like me"
    const val DETAIL =
        "Teach Atlas how you write - sentence length, contractions, words you never use, and " +
            "examples of your own messages - so drafts sound like you, not a chatbot."
    const val SWITCH_LABEL = "Write like me when drafting"
    const val SWITCH_DETAIL =
        "Off by default. Adds a short style block to local drafts only; never to Incognito " +
            "or to an external chatbot."
    const val EMPTY = "No samples yet. Paste one above to begin."
    const val SAMPLE_HINT =
        "Paste a message or email you wrote. Names, dates, amounts, links and numbers are removed " +
            "before it is kept."
    const val FORGET_LABEL = "Forget this sample"
    const val MISSING = "Your PC's Atlas does not have Write like me yet - run apply-patches.ps1 on the PC."
    // The same four lines the desktop page says (voiceprint-settings.js), so
    // the two apps never word one change two ways.
    const val ON_SAID = "Write like me is on."
    const val OFF_SAID = "Write like me is off."
    const val ADD_SAID = "Kept on this PC, with names and numbers removed."
    const val FORGET_SAID = "That sample is gone."

    // How far along each kind is, and where writing from files is brought in.
    // The meter's lines are the PC's own (jarvis_voiceprint.progress); the file
    // import is on the PC, where the files are.
    const val PROGRESS_TITLE = "How far along each kind is"
    const val IMPORT_ON_PC =
        "To bring in writing from documents, saved mail or a ChatGPT or Claude export, open " +
            "Write like me in Settings on your PC."
    const val DELETE_ALL_ON_PC = "To delete all your samples at once, open Write like me on your PC."

    /** One kind of writing on the meter. [fill] is 0 to 1. */
    data class Progress(val label: String, val samples: Int, val line: String, val fill: Float)

    /** One sample the PC has already stripped. */
    data class Sample(val id: String, val text: String, val kind: String)

    data class View(
        val enabled: Boolean,
        val samples: List<Sample>,
        val count: Int,
        val message: String,
        val scrubber: Boolean,
        val progress: List<Progress> = emptyList(),
        val next: String = "",
        val lock: String = "",
    )

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.takeIf { it.isNotBlank() }

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true

    /** `GET /api/voiceprint`, or null when this is not one (an older PC).
     *
     * The PC answers `{"ok", "samples": [...], "count", "voiceprint", "status":
     * {"available", "enabled", "scrubber", ...}}` - measured against
     * `jarvis_voiceprint.handle_get` on 2026-10-20, not assumed. The samples
     * and the count are at the top level; the switch, `available` and
     * `scrubber` are inside `status`. Reading the switch at the top level is
     * not a type error, so it would have shipped silently as always OFF.
     */
    fun parse(body: JsonObject): View? {
        val status = (body["status"] as? JsonObject) ?: body
        if ((status["available"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == false) return null
        val rows = (body["samples"] as? JsonArray) ?: JsonArray(emptyList())
        val samples = rows.mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            val id = o.text("id") ?: return@mapNotNull null
            Sample(id, o.text("text") ?: "", o.text("kind") ?: "sample")
        }
        val count = (body["count"] as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull ?: samples.size
        val message = if (samples.isEmpty()) EMPTY else oMessage(body)
        // Absent from an older PC: nothing is drawn.
        val meter = body["progress"] as? JsonObject
        val progress = ((meter?.get("kinds") as? JsonArray) ?: JsonArray(emptyList())).mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            val label = o.text("label") ?: return@mapNotNull null
            val kept = (o["samples"] as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull ?: 0
            val fill = (o["fill"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull ?: 0.0
            Progress(label, kept, o.text("line") ?: "", fill.coerceIn(0.0, 1.0).toFloat())
        }
        return View(
            enabled = status.flag("enabled"),
            samples = samples,
            count = count,
            message = message,
            scrubber = status.flag("scrubber") || (status["scrubber"] as? JsonPrimitive) == null,
            progress = progress,
            next = meter?.text("next") ?: "",
            lock = body.text("lock") ?: "",
        )
    }

    private fun oMessage(body: JsonObject): String =
        (body["message"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.takeIf { it.isNotBlank() } ?: ""

    fun sampleProblem(text: String): String? {
        val t = text.trim()
        return when {
            t.isEmpty() -> "Write or paste something first."
            t.length > MAX_TEXT -> "That is too long - at most $MAX_TEXT characters."
            else -> null
        }
    }

    /** The question Forget always asks; the desktop says the same in its own words. */
    fun forgetAsk(sample: Sample): String {
        val words = sample.text.trim().take(60)
        return "Forget this sample?" + if (words.isEmpty()) "" else "\n\n\"$words\"" +
            "\n\nIt asks first because it cannot be undone."
    }

    /** The body ONE switch tap sends. The command answers only when the PC accepted it. */
    fun enabledBody(on: Boolean): JsonObject =
        JsonObject(mapOf("enabled" to JsonPrimitive(on)))

    /** The body ONE "Keep this sample" sends. Nothing else is in it. */
    fun addBody(text: String): String =
        JsonObject(mapOf("text" to JsonPrimitive(text))).toString()

    /**
     * The body ONE Forget sends, after the plate's own "are you sure?".
     * `confirm: true` is what the PC enforces; the question is asked in the
     * plate and again by the PC, never skipped by either.
     */
    fun forgetBody(id: String): String =
        JsonObject(mapOf("id" to JsonPrimitive(id), "confirm" to JsonPrimitive(true))).toString()

    /** An older PC has no route: 404, 501, or "not available". */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    /**
     * What to say after a tap: the PC's own sentence when it sent one, else
     * this app's fixed line - and the plain words of a failure (or "run
     * apply-patches.ps1" when the PC has no Write like me yet).
     */
    private fun line(result: ApiResult<JsonObject>, okWords: String): String = when (result) {
        is ApiResult.Ok -> result.value.text("message") ?: okWords
        is ApiResult.Failed ->
            if (missing(result.error)) MISSING else PlainErrors.forApiError(result.error).text
    }

    fun enabledLine(result: ApiResult<JsonObject>, on: Boolean): String =
        line(result, if (on) ON_SAID else OFF_SAID)

    fun addedLine(result: ApiResult<JsonObject>): String = line(result, ADD_SAID)

    fun forgottenLine(result: ApiResult<JsonObject>): String = line(result, FORGET_SAID)

    // ------------------------------------------------ guided training ----
    // The same words the desktop page says (src/voiceprint-training.js); a
    // change to one is a change to both.

    const val TRAINING_TITLE = "Teach Atlas your writing"
    const val TRAINING_DETAIL =
        "About ten minutes. Pick a kind of writing, write a few in your own words, then say which " +
            "of two drafts sounds more like you. Everything stays on your PC."
    const val KIND_LABEL = "Kind of writing"
    const val ADD_KIND_LABEL = "Add a kind of writing"
    const val ADD_KIND_HINT = "For example: Newsletters, Grant applications, Poetry."
    const val ADD_KIND_BUTTON = "Add this kind"
    const val REMOVE_KIND_LABEL = "Remove this kind"
    const val NOTICED_TITLE = "What Atlas has noticed"
    const val NOTICED_NONE = "Nothing yet. Write a few below and Atlas will start to notice."
    const val NOTICED_THIN =
        "Only a few samples of this kind so far, so Atlas also uses your writing in general."
    const val WRITE_TITLE = "1. Write a few in your own words"
    const val WRITE_BUTTON = "Keep this one"
    const val SKIP_BUTTON = "Skip"
    const val PASTE_TITLE = "2. Add real ones (optional)"
    const val PASTE_HINT =
        "Paste something you really wrote, in your own words only - not a message someone sent " +
            "you. Names, dates, amounts, links and numbers are removed before it is kept. What " +
            "was kept is listed below, and you can forget any of it."
    const val TEST_TITLE = "3. Which sounds more like you?"
    const val TEST_BUTTON = "Write two versions"
    const val TEST_NEEDS =
        "Write a few in your own words first (step 1). Atlas needs something to learn from."
    const val PICK_A = "A sounds more like me"
    const val PICK_B = "B sounds more like me"
    const val PICK_NEITHER = "Neither"
    const val FIX_TITLE = "4. Fix one"
    const val FIX_HINT =
        "Change the draft until it is how you would send it, then keep your change. Atlas keeps " +
            "how much you changed as a number and learns from your version."
    const val FIX_BUTTON = "Keep my change"
    const val RESULT_TITLE = "5. How it is going"
    const val RESULT_NONE = "No side-by-side tests yet."
    const val CHECK_TITLE = "Check my own writing"
    const val CHECK_BUTTON = "Score this"

    data class Prompt(val index: Int, val prompt: String)
    data class Task(val index: Int, val task: String)
    data class Kind(val slug: String, val label: String, val builtin: Boolean, val samples: Int)

    /** `GET /api/voiceprint/training` in the shape the plate draws. */
    data class Plan(
        val type: String,
        val label: String,
        val samplesOfType: Int,
        val enough: Boolean,
        val prompts: List<Prompt>,
        val tasks: List<Task>,
        val kinds: List<Kind>,
        val summary: JsonObject,
    )

    private fun JsonObject.int(key: String): Int? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull

    private fun JsonObject.num(key: String): Double? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    /** Never throws: junk rows are dropped, and an empty body is an empty plan. */
    fun parsePlan(body: JsonObject): Plan {
        fun rows(key: String): List<JsonObject> =
            ((body[key] as? JsonArray) ?: JsonArray(emptyList())).mapNotNull { it as? JsonObject }
        val prompts = rows("prompts").mapNotNull { o ->
            o.str("prompt")?.let { Prompt(o.int("index") ?: 0, it) }
        }
        val tasks = rows("tasks").mapNotNull { o ->
            o.str("task")?.let { Task(o.int("index") ?: 0, it) }
        }
        val kinds = rows("types").mapNotNull { o ->
            val slug = o.str("slug") ?: return@mapNotNull null
            Kind(
                slug,
                o.str("label") ?: slug,
                (o["builtin"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull != false,
                o.int("samples") ?: 0,
            )
        }
        return Plan(
            type = body.str("type") ?: "",
            label = body.str("label") ?: "",
            samplesOfType = body.int("samples_of_type") ?: 0,
            enough = (body["enough"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true,
            prompts = prompts,
            tasks = tasks,
            kinds = kinds,
            summary = (body["summary"] as? JsonObject) ?: JsonObject(emptyMap()),
        )
    }

    /** What a kind reads in the picker: its name and how many samples it has. */
    fun kindText(k: Kind): String = if (k.samples > 0) "${k.label} (${k.samples})" else k.label

    /** The plain sentences Atlas noticed for one kind, from `GET /api/voiceprint`. */
    fun noticedLines(body: JsonObject, kind: String): List<String> {
        val profiles = (body["profiles"] as? JsonArray) ?: JsonArray(emptyList())
        val mine = profiles.mapNotNull { it as? JsonObject }.firstOrNull { it.str("slug") == kind }
        val src = (mine?.get("lines") ?: body["lines"]) as? JsonArray ?: return emptyList()
        return src.mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull }
    }

    /** The one sentence after a pick. */
    fun revealLine(result: JsonObject): String {
        val side = if (result.str("voice_is") == "a") "A" else "B"
        val won = (result["picked_voice"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
        return if (won == true) "Good. $side was written in your voice."
        else "$side was written in your voice, the other was plain."
    }

    /** The result lines from the plan's `summary`. Plain words, nothing invented. */
    fun summaryLines(summary: JsonObject): List<String> {
        val out = mutableListOf<String>()
        summary.str("line")?.takeIf { it.isNotBlank() }?.let { out += it }
        val e = summary["edits"] as? JsonObject
        val first = e?.num("first_avg_change_pct")
        val latest = e?.num("latest_avg_change_pct")
        val count = e?.int("count")
        if (first != null && latest != null) {
            out += "You changed about ${Math.round(first)}% of Atlas's drafts at first, and " +
                "about ${Math.round(latest)}% lately."
        } else if (count != null && count > 0) {
            out += "Atlas has learned from $count change${if (count == 1) "" else "s"} you made."
        }
        val v = summary.num("avg_voice_score")
        val p = summary.num("avg_plain_score")
        if (v != null && p != null) {
            out += "Atlas's own score: voice drafts ${"%.2f".format(java.util.Locale.US, v)}, " +
                "plain drafts ${"%.2f".format(java.util.Locale.US, p)} (1 is a perfect match)."
        }
        val vs = summary.num("avg_voice_similarity")
        val ps = summary.num("avg_plain_similarity")
        if (vs != null && ps != null) {
            out += "Style model: voice drafts ${"%.2f".format(java.util.Locale.US, vs)}, " +
                "plain drafts ${"%.2f".format(java.util.Locale.US, ps)} (1 is the same style)."
        }
        return out
    }

    /** The score route's answer as one or two sentences. */
    fun scoreLines(result: JsonObject): List<String> {
        val score = result.num("score")
            ?: return listOf(result.str("note") ?: "Atlas needs a few samples of this kind first.")
        val out = mutableListOf("Atlas scores this ${"%.2f".format(java.util.Locale.US, score)} out of 1 " +
            "against your writing.")
        val leaked = (result["leaked_placeholder"] as? JsonPrimitive)?.takeIf { !it.isString }
            ?.booleanOrNull == true
        val off = (result["off"] as? JsonArray)?.mapNotNull { it as? JsonObject }.orEmpty()
        out += when {
            leaked -> "It has a [name] or [number] left in it."
            off.isNotEmpty() -> "Furthest from you: " +
                (off[0].str("measure") ?: "").replace('_', ' ') + "."
            else -> "It reads close to you on every measure."
        }
        result.num("style_similarity")?.let {
            out += "The style model puts it at ${"%.2f".format(java.util.Locale.US, it)} (1 is the same style)."
        }
        return out
    }

    /** The training read, with the kind asked for (empty = the emptiest kind). */
    fun trainingPath(kind: String): String =
        if (kind.isBlank()) TRAINING_PATH else "$TRAINING_PATH?type=$kind"

    fun addBody(text: String, prompt: String, register: String): String =
        JsonObject(
            mapOf(
                "text" to JsonPrimitive(text),
                "prompt" to JsonPrimitive(prompt),
                "register" to JsonPrimitive(register),
            ),
        ).toString()

    fun draftBody(kind: String, task: Int): String =
        JsonObject(mapOf("type" to JsonPrimitive(kind), "task" to JsonPrimitive(task))).toString()

    fun pickBody(trial: String, pick: String): String =
        JsonObject(mapOf("trial" to JsonPrimitive(trial), "pick" to JsonPrimitive(pick))).toString()

    fun editBody(before: String, after: String, register: String): String =
        JsonObject(
            mapOf(
                "before" to JsonPrimitive(before),
                "after" to JsonPrimitive(after),
                "register" to JsonPrimitive(register),
            ),
        ).toString()

    fun scoreBody(text: String, kind: String): String =
        JsonObject(mapOf("text" to JsonPrimitive(text), "type" to JsonPrimitive(kind))).toString()

    fun addTypeBody(label: String): String =
        JsonObject(mapOf("label" to JsonPrimitive(label))).toString()

    fun removeTypeBody(slug: String): String =
        JsonObject(mapOf("slug" to JsonPrimitive(slug), "confirm" to JsonPrimitive(true))).toString()

    /**
     * One guided-training answer: the PC's body when it said yes, or the words to
     * show when it did not (its own sentence, or the plain words of a failure).
     */
    data class Outcome(val body: JsonObject?, val words: String?)

    fun outcome(result: ApiResult<JsonObject>): Outcome = when (result) {
        is ApiResult.Ok -> {
            val ok = (result.value["ok"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
            if (ok == false) {
                Outcome(null, result.value.text("message") ?: "The PC refused that.")
            } else {
                Outcome(result.value, null)
            }
        }
        is ApiResult.Failed ->
            Outcome(null, if (missing(result.error)) MISSING else PlainErrors.forApiError(result.error).text)
    }
}
